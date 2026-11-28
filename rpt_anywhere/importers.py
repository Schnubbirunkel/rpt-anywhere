"""Import games from Heroic Games Launcher and Lutris.

Reads their own settings – executable, arguments, working folder, Wine/Proton version,
prefix and environment variables – so the games start the same way as there.
Standard library only (Lutris' YAML is read with a small parser if PyYAML is missing).
"""
from __future__ import annotations

import base64
import configparser
import json
import os
import re
import shlex
import shutil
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


# =========================================================================== desktop files
def _desktop_dirs() -> list[Path]:
    dirs = [HOME / ".local/share/applications", HOME / ".local/share/flatpak/exports/share/applications"]
    try:
        cfg = (HOME / ".config/user-dirs.dirs").read_text()
        m = re.search(r'XDG_DESKTOP_DIR="([^"]+)"', cfg)
        if m:
            dirs.append(Path(m.group(1).replace("$HOME", str(HOME))))
    except OSError:
        pass
    dirs += [HOME / "Desktop", HOME / "Schreibtisch"]
    out, seen = [], set()
    for d in dirs:
        if d.is_dir() and d.resolve() not in seen:
            seen.add(d.resolve())
            out.append(d)
    return out


def _read_desktop(p: Path) -> dict:
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read_string(p.read_text(encoding="utf-8", errors="replace"))
    except (OSError, configparser.Error):
        return {}
    return dict(cp["Desktop Entry"]) if cp.has_section("Desktop Entry") else {}


def _clean_exec(cmd: str) -> str:
    """Exec= line without field codes (%f, %U, …) and Flatpak's @@ file markers."""
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return cmd
    parts = [a for a in parts if not re.fullmatch(r"%[a-zA-Z]", a) and a not in ("@@", "@@u")]
    parts = [a for a in parts if a != "--file-forwarding"]
    return " ".join(shlex.quote(a) for a in parts)


def _image_from_icon(icon: str) -> str:
    return icon if icon and os.path.isabs(icon) and icon.lower().endswith((".png", ".jpg", ".jpeg")) \
        and os.path.exists(icon) else ""


# =========================================================================== Faugus Launcher
def import_faugus() -> ImportResult:
    res = ImportResult("Faugus Launcher")
    variants = [(HOME / ".local/share/faugus-launcher", False),
                (HOME / ".var/app/io.github.Faugus.faugus-launcher/data/faugus-launcher", True)]
    for data, flatpak in variants:
        games = _json(data / "games.json")
        if games is None:
            continue
        res.found = True
        if flatpak:
            base = "flatpak run --command=/app/bin/faugus-launcher io.github.Faugus.faugus-launcher"
        else:
            base = shlex.quote(shutil.which("faugus-launcher") or "faugus-launcher")
        for e in games if isinstance(games, list) else []:
            gid, title = str(e.get("gameid") or ""), e.get("title") or ""
            if not gid:
                continue
            if e.get("runner") == "Steam":
                res.skipped.append(f"{title} (Steam game – it's in the library already)")
                continue
            g = Game(name=title or gid, runner="command", exe=f"{base} --game {shlex.quote(gid)}",
                     workdir=str(Path(e.get("path") or "").parent) if e.get("path") else "",
                     source=f"faugus:{gid}")
            for p in (data / "banners" / f"{gid}.png", Path(e.get("cover") or "/nonexistent"),
                      data / "covers" / f"{gid}.png", Path(e.get("icon") or "/nonexistent")):
                if p.is_file():
                    g.image = str(p)
                    break
            res.games.append(g)
    return res


# =========================================================================== Kisel
def import_kisel() -> ImportResult:
    """Kisel has no library of its own: its games are its desktop shortcuts (*.kisel.desktop)."""
    res = ImportResult("Kisel")
    res.found = bool(shutil.which("kisel")) or (HOME / ".var/app/io.github.seinedkoda.kisel").is_dir() \
        or (HOME / ".config/kisel").is_dir()
    seen = set()
    for d in _desktop_dirs():
        for f in sorted(d.glob("*.kisel.desktop")):
            if f.name in seen:
                continue
            seen.add(f.name)
            res.found = True
            e = _read_desktop(f)
            cmd = _clean_exec(e.get("Exec", ""))
            if not cmd:
                res.skipped.append(f"{f.name} (no Exec line)")
                continue
            exe = ""
            try:
                parts = shlex.split(cmd)
                exe = next((a for a in reversed(parts) if a.lower().endswith((".exe", ".bat", ".msi", ".lnk"))), "")
            except ValueError:
                pass
            g = Game(name=e.get("Name") or f.name[:-len(".kisel.desktop")], runner="command", exe=cmd,
                     workdir=str(Path(exe).parent) if exe else "", source=f"kisel:{f.name}",
                     image=_image_from_icon(e.get("Icon", "")))
            res.games.append(g)
    return res


# =========================================================================== Xodus Nexus
def import_nexus() -> ImportResult:
    res = ImportResult("Xodus Nexus")
    jobs = []
    for prof in (HOME / ".config/xodus-nexus", HOME / ".config/Nexus Launcher"):
        state = _json(prof / "launcher-state.json")
        if state is None:
            continue
        res.found = True
        entry = prof / "shortcuts" / "launch-game"
        for e in state.get("games") or []:
            gid, title = str(e.get("id") or ""), e.get("title") or ""
            if not gid:
                continue
            if e.get("installState") not in ("ready", "imported"):
                res.skipped.append(f"{title or gid} (not fully installed)")
                continue
            if not entry.exists():
                res.skipped.append(f"{title or gid} (open Xodus Nexus once so it creates its launch helper)")
                continue
            g = Game(name=title or gid, runner="command",
                     exe=f"/bin/sh {shlex.quote(str(entry))} {shlex.quote(gid)}",
                     workdir=e.get("path") or "", source=f"nexus:{gid}")
            data_url = e.get("coverDataUrl") or ""
            if data_url.startswith("data:image/"):
                try:
                    head, b64 = data_url.split(",", 1)
                    ext = ".png" if "png" in head else ".jpg"
                    COVERS.mkdir(parents=True, exist_ok=True)
                    dest = COVERS / f"nexus-{re.sub(r'[^A-Za-z0-9_-]+', '_', gid)}{ext}"
                    dest.write_bytes(base64.b64decode(b64))
                    g.image = str(dest)
                except (ValueError, OSError):
                    pass
            res.games.append(g)
            jobs.append((g, e.get("coverUrl") or "", f"nexus-{gid}"))
    _fetch_covers(jobs)
    return res


# =========================================================================== Recomp / GitHub Launcher
_RECOMP_BIN = re.compile(r"(githublauncher|n64recomplauncher|recomplauncher)", re.I)


def _recomp_dirs() -> list[Path]:
    """Folders of a (portable) GithubLauncher / N64RecompLauncher installation."""
    found: list[Path] = []
    # 1) launchers referenced by its desktop shortcuts ("… --run <name>")
    for d in _desktop_dirs():
        for f in d.glob("*.desktop"):
            ex = _read_desktop(f).get("Exec", "")
            try:
                parts = shlex.split(ex)
            except ValueError:
                continue
            if parts and _RECOMP_BIN.search(os.path.basename(parts[0])) and "--run" in parts:
                found.append(Path(parts[0]).resolve().parent)
    # 2) usual places for portable apps
    for base in (HOME / "Applications", HOME / "Games", HOME / ".local/share", HOME / "Downloads",
                 HOME / "Programme", HOME / "Apps", HOME / "opt"):
        if not base.is_dir():
            continue
        for depth_glob in ("*", "*/*"):
            for p in base.glob(depth_glob):
                if p.is_file() and _RECOMP_BIN.search(p.name) and os.access(p, os.X_OK):
                    found.append(p.parent)
    out, seen = [], set()
    for d in found:
        if d not in seen and ((d / "settings.json").exists() or (d / "Apps").is_dir()):
            seen.add(d)
            out.append(d)
    return out


def _pick_executable(folder: Path) -> str:
    sel = folder / "selected_executable.txt"
    if sel.exists():
        p = sel.read_text(errors="replace").strip()
        if os.path.exists(p):
            return p
    cands = []
    for p in list(folder.glob("*")) + list(folder.glob("*/*")):
        if not p.is_file() or p.suffix.lower() in (".so", ".txt", ".json", ".md", ".png", ".ini", ".cfg", ".dll"):
            continue
        try:
            head = p.open("rb").read(4)
        except OSError:
            continue
        if (head == b"\x7fELF" and os.access(p, os.X_OK)) or p.suffix.lower() in (".appimage",):
            cands.append(p)
        elif p.suffix.lower() == ".exe":
            cands.append(p)
    # native before Windows, shallow before deep, larger (the game) before small helpers
    cands.sort(key=lambda p: (p.suffix.lower() == ".exe", len(p.relative_to(folder).parts),
                              -p.stat().st_size))
    return str(cands[0]) if cands else ""


def import_recomp() -> ImportResult:
    res = ImportResult("Recomp Launcher")
    for d in _recomp_dirs():
        res.found = True
        settings = _json(d / "settings.json") or {}
        apps_dir = Path(os.path.expanduser(settings.get("AppsPath") or "")) if settings.get("AppsPath") else d / "Apps"
        names = {}
        for e in ((_json(d / "apps.json") or {}).get("apps") or []):
            if e.get("folderName"):
                names[e["folderName"]] = e.get("name") or e["folderName"]
        if not apps_dir.is_dir():
            continue
        for folder in sorted(p for p in apps_dir.iterdir() if p.is_dir()):
            exe = _pick_executable(folder)
            name = names.get(folder.name) or re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", folder.name).replace("_", " ")
            if not exe:
                res.skipped.append(f"{name} (no start file – not downloaded yet?)")
                continue
            g = Game(name=name, runner="proton" if exe.lower().endswith(".exe") else "native", exe=exe,
                     workdir=str(Path(exe).parent), source=f"recomp:{folder.name}")
            icons = d / "Cache" / "Icons"
            if icons.is_dir():
                hit = next((p for p in icons.glob(f"{folder.name}*") if p.suffix.lower() in (".png", ".jpg")), None)
                if hit:
                    g.image = str(hit)
            res.games.append(g)
    return res


IMPORTERS = {
    "heroic": ("Heroic", import_heroic),
    "lutris": ("Lutris", import_lutris),
    "faugus": ("Faugus Launcher", import_faugus),
    "kisel": ("Kisel", import_kisel),
    "nexus": ("Xodus Nexus", import_nexus),
    "recomp": ("Recomp Launcher", import_recomp),
}


def import_all() -> list[ImportResult]:
    out = []
    for _key, (_name, fn) in IMPORTERS.items():
        try:
            out.append(fn())
        except Exception as e:      # noqa: BLE001 – one broken launcher mustn't stop the rest
            log.warning("import %s: %s", _name, e)
    return out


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

