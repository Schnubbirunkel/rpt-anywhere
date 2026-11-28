"""Import games from Heroic Games Launcher and Lutris.

Reads their own settings – executable, arguments, working folder, Wine/Proton version,
prefix and environment variables – so the games start the same way as there.
Standard library only (Lutris' YAML is read with a small parser if PyYAML is missing).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .config import CACHE_DIR, Game
from .log import log

HOME = Path.home()
COVERS = CACHE_DIR / "covers"


@dataclass
class ImportResult:
    source: str
    found: bool = False                   # launcher installed at all
    games: list[Game] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)   # "name (reason)"


# =========================================================================== helpers
def _json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _first(*paths: Path) -> Path | None:
    return next((p for p in paths if p.exists()), None)


def _win_rel(base: str, rel: str) -> str:
    """Join a (possibly Windows-style) relative path to base, case-insensitively."""
    rel = (rel or "").replace("\\", "/").lstrip("/")
    if not rel:
        return ""
    if os.path.isabs(rel):
        return rel
    cur = Path(base)
    for part in rel.split("/"):
        if part in ("", "."):
            continue
        nxt = cur / part
        if not nxt.exists() and cur.is_dir():
            low = part.lower()
            nxt = next((c for c in cur.iterdir() if c.name.lower() == low), nxt)
        cur = nxt
    return str(cur)


def _cover(url: str, key: str) -> str:
    """Download cover art once into the cache (best effort)."""
    if not url or not url.startswith("http"):
        return ""
    COVERS.mkdir(parents=True, exist_ok=True)
    ext = ".png" if ".png" in url.lower() else ".jpg"
    dest = COVERS / (re.sub(r"[^A-Za-z0-9_.-]+", "_", key) + ext)
    if dest.exists() and dest.stat().st_size > 0:
        return str(dest)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "rpt-anywhere"})
        with urllib.request.urlopen(req, timeout=8) as r:
            data = r.read(8 * 1024 * 1024)
        if data:
            dest.write_bytes(data)
            return str(dest)
    except Exception as e:      # noqa: BLE001 – a missing cover is fine
        log.debug("cover %s: %s", url, e)
    return ""


def _runner_for(exe: str, platform: str) -> str:
    if platform.lower() in ("linux", "native") or not exe.lower().endswith((".exe", ".bat", ".msi")):
        return "native"
    return "proton"


# =========================================================================== Heroic
def heroic_dirs() -> list[Path]:
    return [p for p in (HOME / ".config/heroic",
                        HOME / ".var/app/com.heroicgameslauncher.hgl/config/heroic") if p.is_dir()]


def _heroic_settings(base: Path, app: str) -> dict:
    defaults = ((_json(base / "config.json") or {}).get("defaultSettings") or {})
    own = (_json(base / "GamesConfig" / f"{app}.json") or {}).get(app) or {}
    return {**defaults, **own}


def _apply_heroic_settings(g: Game, st: dict, base: Path):
    wv = st.get("wineVersion") or {}
    bin_ = os.path.expanduser(wv.get("bin") or "")
    kind = (wv.get("type") or "").lower()
    prefix = os.path.expanduser(st.get("winePrefix") or "")
    if g.runner != "native":
        if kind == "proton" or bin_.endswith("/proton"):
            g.runner, g.proton = "proton", str(Path(bin_).parent) if bin_ else ""
        elif bin_ and os.path.exists(bin_):
            g.runner, g.wine = "wine", bin_
        g.prefix = prefix
    env = {}
    for o in st.get("enviromentOptions") or st.get("environmentOptions") or []:
        if isinstance(o, dict) and o.get("key"):
            env[str(o["key"])] = str(o.get("value", ""))
    g.env.update(env)
    if st.get("launcherArgs"):
        g.args = (g.args + " " + str(st["launcherArgs"])).strip()
    target = os.path.expanduser(st.get("targetExe") or "")
    if target and os.path.exists(target):
        g.exe = target


def _gog_play_task(install: str, app: str) -> tuple[str, str, str]:
    info = Path(install) / f"goggame-{app}.info"
    if not info.exists():
        cand = list(Path(install).glob("goggame-*.info")) if os.path.isdir(install) else []
        info = cand[0] if cand else info
    data = _json(info) or {}
    tasks = data.get("playTasks") or []
    task = next((t for t in tasks if t.get("isPrimary")), None) \
        or next((t for t in tasks if t.get("category") == "game" and t.get("path")), None)
    if not task:
        return "", "", ""
    exe = _win_rel(install, task.get("path", ""))
    wd = _win_rel(install, task.get("workingDir", "")) or str(Path(exe).parent)
    return exe, task.get("arguments", "") or "", wd


def import_heroic() -> ImportResult:
    res = ImportResult("Heroic")
    jobs = []
    for base in heroic_dirs():
        res.found = True
        # ---- GOG
        titles, arts = {}, {}
        for lib in (base / "gog_store/library.json", base / "store_cache/gog_library.json"):
            for e in ((_json(lib) or {}).get("games") or []):
                if isinstance(e, dict) and e.get("app_name"):
                    titles.setdefault(e["app_name"], e.get("title") or "")
                    arts.setdefault(e["app_name"], e.get("art_square") or e.get("art_cover") or "")
        for e in ((_json(base / "gog_store/installed.json") or {}).get("installed") or []):
            app = str(e.get("appName") or "")
            if not app or e.get("is_dlc"):
                continue
            name = titles.get(app) or Path(e.get("install_path", "")).name or app
            install = e.get("install_path", "")
            plat = e.get("platform", "windows")
            if plat == "linux":
                exe = next((str(p) for p in (Path(install) / "start.sh",) if p.exists()), "")
                args, wd = "", install
            else:
                exe, args, wd = _gog_play_task(install, app)
            if not exe:
                res.skipped.append(f"{name} (no start file)")
                continue
            g = Game(name=name, runner=_runner_for(exe, plat), exe=exe, args=args, workdir=wd,
                     source=f"heroic:gog:{app}")
            _apply_heroic_settings(g, _heroic_settings(base, app), base)
            res.games.append(g)
            jobs.append((g, arts.get(app, ""), f"heroic-gog-{app}"))
        # ---- Epic (legendary)
        leg = _first(base / "legendaryConfig/legendary/installed.json",
                     HOME / ".config/legendary/installed.json")
        epic_arts = {}
        for e in ((_json(base / "store_cache/legendary_library.json") or {}).get("library") or []):
            if isinstance(e, dict) and e.get("app_name"):
                epic_arts[e["app_name"]] = e.get("art_square") or e.get("art_cover") or ""
        for app, e in ((_json(leg) or {}) if leg else {}).items():
            if not isinstance(e, dict) or e.get("is_dlc"):
                continue
            install = e.get("install_path", "")
            exe = _win_rel(install, e.get("executable", ""))
            name = e.get("title") or app
            if not exe:
                res.skipped.append(f"{name} (no start file)")
                continue
            g = Game(name=name, runner=_runner_for(exe, e.get("platform", "Windows")), exe=exe,
                     args=" ".join(e.get("launch_parameters", "").split()) if isinstance(
                         e.get("launch_parameters"), str) else "",
                     workdir=str(Path(exe).parent), source=f"heroic:epic:{app}")
            _apply_heroic_settings(g, _heroic_settings(base, app), base)
            res.games.append(g)
            jobs.append((g, epic_arts.get(app, ""), f"heroic-epic-{app}"))
        # ---- Amazon (nile)
        for e in (_json(base / "nile_config/nile/installed.json") or []):
            if not isinstance(e, dict):
                continue
            app, install = str(e.get("id") or ""), e.get("path", "")
            exe = ""
            fuel = _json(Path(install) / "fuel.json") or {}
            main = (fuel.get("Main") or {})
            if main.get("Command"):
                exe = _win_rel(install, main["Command"])
            name = Path(install).name or app
            if not exe:
                res.skipped.append(f"{name} (no start file)")
                continue
            g = Game(name=name, runner="proton", exe=exe, args=" ".join(main.get("Args") or []),
                     workdir=_win_rel(install, main.get("WorkingSubdirOverride", "")) or str(Path(exe).parent),
                     source=f"heroic:amazon:{app}")
            _apply_heroic_settings(g, _heroic_settings(base, app), base)
            res.games.append(g)
        # ---- added by hand in Heroic ("sideloaded")
        for e in ((_json(base / "sideload_apps/library.json") or {}).get("games") or []):
            app = e.get("app_name", "")
            inst = e.get("install") or {}
            exe = os.path.expanduser(inst.get("executable") or "")
            name = e.get("title") or app
            if not exe:
                res.skipped.append(f"{name} (no start file)")
                continue
            plat = inst.get("platform", "windows")
            g = Game(name=name, runner=_runner_for(exe, plat), exe=exe, workdir=str(Path(exe).parent),
                     source=f"heroic:sideload:{app}")
            _apply_heroic_settings(g, _heroic_settings(base, app), base)
            res.games.append(g)
            jobs.append((g, e.get("art_square") or e.get("art_cover") or "", f"heroic-side-{app}"))
    _fetch_covers(jobs)
    return res


# =========================================================================== Lutris
def _mini_yaml(text: str) -> dict:
    """Enough YAML for Lutris game files: nested maps by indentation, scalars, '- ' lists."""
    root: dict = {}
    stack: list[tuple[int, object]] = [(-1, root)]
    last_key: tuple[dict, str] | None = None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        ind = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        while stack and ind <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if line.startswith("- "):
            if last_key and isinstance(last_key[0].get(last_key[1]), dict) and not last_key[0][last_key[1]]:
                last_key[0][last_key[1]] = []
                parent = last_key[0][last_key[1]]
                stack.append((ind - 1, parent))
            if isinstance(parent, list):
                parent.append(_scalar(line[2:]))
            continue
        if ":" not in line or not isinstance(parent, dict):
            continue
        k, _sep, v = line.partition(":")
        k, v = k.strip().strip("'\""), v.strip()
        if v in ("", "|", ">"):
            parent[k] = {}
            stack.append((ind, parent[k]))
            last_key = (parent, k)
        else:
            parent[k] = _scalar(v)
            last_key = None
    return root


def _scalar(v: str):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    return v


def _load_yaml(p: Path) -> dict:
    try:
        text = p.read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        import yaml       # type: ignore
        return yaml.safe_load(text) or {}
    except Exception:     # noqa: BLE001 – no PyYAML or odd file: fall back
        return _mini_yaml(text)


def lutris_dirs() -> list[tuple[Path, list[Path]]]:
    """(pga.db, [game config folders]) for native and Flatpak Lutris."""
    out = []
    for data, conf in ((HOME / ".local/share/lutris", HOME / ".config/lutris"),
                       (HOME / ".var/app/net.lutris.Lutris/data/lutris",
                        HOME / ".var/app/net.lutris.Lutris/config/lutris")):
        db = data / "pga.db"
        if db.exists():
            out.append((db, [data / "games", conf / "games"]))
    return out


def _lutris_wine(version: str, data: Path) -> tuple[str, str]:
    """('proton'|'wine', path) for a Lutris wine version name."""
    if not version:
        return "", ""
    for d in (data / "runners/proton" / version,
              HOME / ".local/share/Steam/compatibilitytools.d" / version,
              HOME / ".steam/root/compatibilitytools.d" / version):
        if (d / "proton").is_file():
            return "proton", str(d)
    w = data / "runners/wine" / version / "bin/wine"
    if w.exists():
        return "wine", str(w)
    if "proton" in version.lower():
        for base in (data / "runners/proton", HOME / ".local/share/Steam/compatibilitytools.d"):
            if base.is_dir():
                hits = sorted((p for p in base.iterdir() if (p / "proton").is_file()), reverse=True)
                if hits:
                    return "proton", str(hits[0])
    return "", ""


def import_lutris() -> ImportResult:
    res = ImportResult("Lutris")
    for db, conf_dirs in lutris_dirs():
        res.found = True
        data = db.parent
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            con.row_factory = sqlite3.Row
            rows = con.execute("SELECT * FROM games WHERE installed = 1").fetchall()
            con.close()
        except sqlite3.Error as e:
            log.warning("Lutris: %s", e)
            continue
        for r in rows:
            keys = r.keys()
            name, slug, runner = r["name"], r["slug"], (r["runner"] or "")
            directory = r["directory"] if "directory" in keys else ""
            cfgname = r["configpath"] if "configpath" in keys else ""
            cfg = {}
            for d in conf_dirs:
                p = d / f"{cfgname}.yml"
                if cfgname and p.exists():
                    cfg = _load_yaml(p)
                    break
            gsec = cfg.get("game") or {}
            exe = str(gsec.get("exe") or "")
            if exe and not os.path.isabs(os.path.expanduser(exe)):
                exe = str(Path(directory or "") / exe)
            exe = os.path.expanduser(exe)
            args = str(gsec.get("args") or "")
            wd = os.path.expanduser(str(gsec.get("working_dir") or "")) or (str(Path(exe).parent) if exe else "")
            env = {str(k): str(v) for k, v in ((cfg.get("system") or {}).get("env") or {}).items()}
            if runner == "linux":
                g = Game(name=name, runner="native", exe=exe, args=args, workdir=wd, env=env)
            elif runner == "wine":
                kind, path = _lutris_wine(str((cfg.get("wine") or {}).get("version") or ""), data)
                g = Game(name=name, runner=kind or "proton", exe=exe, args=args, workdir=wd, env=env,
                         prefix=os.path.expanduser(str(gsec.get("prefix") or directory or "")))
                if kind == "proton":
                    g.proton = path
                elif kind == "wine":
                    g.wine = path
            else:
                res.skipped.append(f"{name} ({runner or '?'} isn't supported)")
                continue
            if not exe:
                res.skipped.append(f"{name} (no start file)")
                continue
            g.source = f"lutris:{slug or r['id']}"
            for p in (data / "coverart" / f"{slug}.jpg", data / "banners" / f"{slug}.jpg",
                      HOME / ".cache/lutris/coverart" / f"{slug}.jpg",
                      HOME / ".cache/lutris/banners" / f"{slug}.jpg"):
                if p.exists():
                    g.image = str(p)
                    break
            res.games.append(g)
    return res


# =========================================================================== shared
def _fetch_covers(jobs: list[tuple[Game, str, str]]):
    jobs = [j for j in jobs if j[1] and not j[0].image]
    if not jobs:
        return
    with ThreadPoolExecutor(max_workers=6) as ex:
        for (g, _url, _key), path in zip(jobs, ex.map(lambda j: _cover(j[1], j[2]), jobs)):
            if path:
                g.image = path


def merge(existing: list[Game], new: list[Game]) -> tuple[int, int]:
    """Add new games, refresh already imported ones (same source). Returns (added, updated)."""
    by_src = {g.source: g for g in existing if g.source}
    added = updated = 0
    for g in new:
        old = by_src.get(g.source)
        if old:
            changed = False
            for f in ("exe", "args", "workdir", "runner", "proton", "wine", "prefix"):
                if getattr(old, f) != getattr(g, f):
                    setattr(old, f, getattr(g, f))
                    changed = True
            for k, v in g.env.items():
                if old.env.get(k) != v:
                    old.env[k] = v
                    changed = True
            if g.image and not old.image:
                old.image = g.image
                changed = True
            updated += changed
        else:
            existing.append(g)
            added += 1
    return added, updated

