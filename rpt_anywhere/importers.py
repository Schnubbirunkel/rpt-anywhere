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


# =========================================================================== desktop files & helpers
def _expand(path: str) -> str:
    s = (path or "").strip().strip('"').strip("'")
    if s.startswith("file://"):
        from urllib.parse import unquote
        s = unquote(s[len("file://"):])
    return os.path.expanduser(s) if s else ""


def _desktop_dirs() -> list[Path]:
    dirs = [HOME / ".local/share/applications", HOME / ".local/share/flatpak/exports/share/applications"]
    try:
        cfg = (HOME / ".config/user-dirs.dirs").read_text(encoding="utf-8", errors="replace")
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


def _image_from_icon(icon: str) -> str:
    icon = _expand(icon)
    return icon if icon and os.path.isabs(icon) and icon.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) \
        and os.path.exists(icon) else ""


def _resolve_proton_name(name: str) -> str:
    """Resolve a Proton/compat tool name (from Faugus/Kisel) to a directory containing 'proton'."""
    name = (name or "").strip()
    if not name or name.lower() in ("default", "linux-native", "steam", "proton-default", "auto"):
        return ""
    exp = _expand(name)
    if os.path.isdir(exp) and (Path(exp) / "proton").is_file():
        return exp
    if os.path.isfile(exp) and Path(exp).name == "proton":
        return str(Path(exp).parent)
    if name.lower().startswith("proton-cachyos") and "system" in name.lower():
        for sys_p in (Path("/usr/share/steam/compatibilitytools.d/proton-cachyos-slr"),
                      Path("/usr/share/steam/compatibilitytools.d/proton-cachyos")):
            if (sys_p / "proton").is_file():
                return str(sys_p)
    compat_dirs = [
        HOME / ".local/share/Steam/compatibilitytools.d",
        HOME / ".steam/root/compatibilitytools.d",
        HOME / ".steam/steam/compatibilitytools.d",
        Path("/usr/share/steam/compatibilitytools.d"),
        HOME / ".var/app/com.valvesoftware.Steam/data/Steam/compatibilitytools.d",
        HOME / ".local/share/Steam/steamapps/common",
    ]
    low = name.lower()
    for d in compat_dirs:
        if not d.is_dir():
            continue
        direct = d / name
        if (direct / "proton").is_file():
            return str(direct)
        for child in d.iterdir():
            if child.is_dir() and child.name.lower() == low and (child / "proton").is_file():
                return str(child)
    return ""


def _prefix_drive_c(prefix: Path) -> Path | None:
    """Return drive_c inside either a plain Wine prefix (<prefix>/drive_c) or Proton prefix (<prefix>/pfx/drive_c)."""
    for cand in (prefix / "drive_c", prefix / "pfx" / "drive_c"):
        if cand.is_dir():
            return cand
    return None


_JUNK = re.compile(r"(unins\d*|uninstall|setup|install|vcredist|vc_redist|dxsetup|dotnet|directx|"
                   r"crash|report|launcherpatcher|ue4prereq|prereq|easyanticheat|(?<![a-z])eac(?:launcher|(?![a-z]))|battleye|be_service|"
                   r"redist|update|updater|helper|config|settings|cefprocess|webhelper|7z|unitycrashhandler|"
                   r"qtwebengineprocess|createdump|dxwebsetup)", re.I)
_SKIP_DIRS = {"windows", "programdata", "users", "program files/common files",
              "program files (x86)/common files", "program files/windows nt",
              "program files (x86)/windows nt", "program files/internet explorer",
              "program files (x86)/internet explorer", "program files/windows media player",
              "program files (x86)/windows media player", "program files/microsoft.net",
              "program files (x86)/microsoft.net", "program files (x86)/microsoft",
              "program files/microsoft", "program files/steam", "program files (x86)/steam"}


def windows_games_in(drive_c: Path) -> list[str]:
    """Best guess for the games installed in a Wine/Proton prefix: per install folder the biggest
    .exe that isn't an installer, redistributable or crash handler."""
    if not drive_c.is_dir():
        return []
    best: dict[Path, tuple[int, str]] = {}
    for root, dirs, files in os.walk(drive_c):
        rel = Path(root).relative_to(drive_c)
        low = str(rel).lower()
        if low in _SKIP_DIRS or len(rel.parts) > 5:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if f"{low}/{d.lower()}".lstrip("./") not in _SKIP_DIRS
                   and d.lower() not in ("windows", "programdata", "users")]
        for f in files:
            if not f.lower().endswith(".exe") or _JUNK.search(f):
                continue
            p = Path(root) / f
            parts = rel.parts
            if parts and parts[0].lower() in ("program files", "program files (x86)", "games", "gog games") and len(parts) > 1:
                key = drive_c / parts[0] / parts[1]
            elif parts:
                key = drive_c / parts[0]
            else:
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size < 50_000:
                continue
            if key not in best or size > best[key][0]:
                best[key] = (size, str(p))
    return [v[1] for v in best.values()]


def _nice_name(exe: str, drive_c: Path) -> str:
    try:
        rel = Path(exe).relative_to(drive_c).parts
    except ValueError:
        return Path(exe).stem
    folder = rel[1] if rel and rel[0].lower() in ("program files", "program files (x86)", "games", "gog games") \
        and len(rel) > 2 else (rel[0] if rel else Path(exe).stem)
    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", folder).replace("_", " ").strip()


# =========================================================================== Faugus Launcher
def _faugus_files() -> list[tuple[Path, Path]]:
    """Return (games.json, base_dir) pairs for native and Flatpak Faugus Launcher."""
    bases = [
        HOME / ".config/faugus-launcher",
        HOME / ".local/share/faugus-launcher",
        HOME / ".var/app/io.github.Faugus.faugus-launcher/config/faugus-launcher",
        HOME / ".var/app/io.github.Faugus.faugus-launcher/data/faugus-launcher",
    ]
    out: list[tuple[Path, Path]] = []
    seen: set[str] = set()
    for base in bases:
        gj = base / "games.json"
        if gj.is_file():
            key = os.path.realpath(str(gj))
            if key not in seen:
                seen.add(key)
                out.append((gj, base))
    return out


def _faugus_game_from_entry(e: dict, base: Path) -> tuple[Game | None, str]:
    """Build a direct-launch Game from a Faugus games.json entry (no faugus-launcher/umu wrapper,
    so Steam's Donor AppID and overlay stay attached for Remote Play Together)."""
    from .launcher import parse_launch_options

    gid = str(e.get("gameid") or "").strip()
    title = str(e.get("title") or gid).strip()
    raw_path = _expand(str(e.get("path") or ""))
    raw_runner = str(e.get("runner") or "").strip()
    if not gid:
        gid = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "game"
    if not raw_path or raw_path.isdigit() or raw_runner.lower() == "steam":
        return None, f"{title or gid} (Steam game – it's in the library already)"

    env: dict[str, str] = {}
    extra_args: list[str] = []
    launch_args = str(e.get("launch_arguments") or "").strip()     # no _expand(): it strips quotes
    if launch_args:
        if "%command%" in launch_args:
            s_env, _wrap, s_args = parse_launch_options(launch_args)
            env.update(s_env)
            extra_args.extend(s_args)
        else:
            try:
                toks = shlex.split(launch_args)
            except ValueError:
                toks = launch_args.split()
            for tok in toks:
                if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tok):
                    k, _sep, v = tok.partition("=")
                    env[k] = v
                else:
                    extra_args.append(tok)
    game_args = str(e.get("game_arguments") or "").strip()
    args = " ".join([*map(shlex.quote, extra_args), *([game_args] if game_args else [])]).strip()

    if raw_runner.lower() == "linux-native":
        runner = "native"
        proton = ""
    else:
        runner = _runner_for(raw_path, "windows")
        proton = _resolve_proton_name(raw_runner) if runner == "proton" else ""
    prefix = _expand(str(e.get("prefix") or "")) if runner != "native" else ""
    wd = str(Path(raw_path).parent)
    img = ""
    # Search both data and config dirs (covers/banners often live in share while games.json may live in config or share)
    alt_bases = [base]
    if base.parent.name == "config":
        alt_bases.append(base.parent.parent / "data" / base.name)
    elif base.parent.name == "data":
        alt_bases.append(base.parent.parent / "config" / base.name)
    elif str(base).endswith(".config/faugus-launcher"):
        alt_bases.append(HOME / ".local/share/faugus-launcher")
    cands: list[Path | None] = []
    for b in alt_bases:
        cands.extend([
            b / "covers" / f"{gid}.png",
            b / "covers" / f"{gid}.jpg",
            b / "banners" / f"{gid}.png",
            b / "banners" / f"{gid}.jpg",
            b / "icons" / f"{gid}.png",
        ])
    cands.extend([
        Path(_expand(str(e.get("cover") or ""))) if e.get("cover") else None,
        Path(_expand(str(e.get("icon") or ""))) if e.get("icon") else None,
    ])
    for cand in cands:
        if cand and cand.is_file() and cand.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            img = str(cand)
            break

    g = Game(
        name=title or gid,
        runner=runner,
        exe=raw_path,
        args=args,
        workdir=wd,
        env=env,
        proton=proton,
        prefix=prefix,
        image=img,
        source=f"faugus:{gid}",
    )
    return g, ""


def import_faugus() -> ImportResult:
    res = ImportResult("Faugus Launcher")
    seen_ids: set[str] = set()
    for gj, base in _faugus_files():
        res.found = True
        entries = _json(gj)
        if not isinstance(entries, list):
            continue
        for e in entries:
            if not isinstance(e, dict):
                continue
            gid = str(e.get("gameid") or "").strip()
            if gid and gid in seen_ids:
                continue
            g, skip = _faugus_game_from_entry(e, base)
            if not g:
                if skip:
                    res.skipped.append(skip)
                continue
            seen_ids.add(g.source)
            res.games.append(g)
    return res


# =========================================================================== Kisel
def _read_qsettings(path: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Read a Qt INI config file (kisel.conf / prefix.conf) -> (general_kv, env_kv)."""
    general: dict[str, str] = {}
    env: dict[str, str] = {}
    if not path.is_file():
        return general, env
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
    except (OSError, configparser.Error):
        return general, env
    for sec in cp.sections() + ["DEFAULT"]:
        items = cp.defaults().items() if sec == "DEFAULT" else cp.items(sec)
        if sec.lower() in ("env", "environment"):
            for k, v in items:
                env[k] = v.strip().strip('"')
        else:
            for k, v in items:
                general[k] = v.strip().strip('"')
    return general, env


def _kisel_config() -> tuple[bool, list[Path], dict[str, str], dict[str, str]]:
    """Read Kisel's config files -> (found, prefix_root_dirs, general_kv, env_kv)."""
    found = bool(shutil.which("kisel")) or (HOME / ".var/app/io.github.seinedkoda.kisel").is_dir() \
        or (HOME / ".config/kisel").is_dir() or (HOME / ".config/Kisel").is_dir()
    conf_paths = [
        HOME / ".config/kisel/kisel.conf",
        HOME / ".config/Kisel/Kisel.conf",
        HOME / ".config/seinedkoda/kisel.conf",
        HOME / ".var/app/io.github.seinedkoda.kisel/config/kisel/kisel.conf",
        HOME / ".var/app/io.github.seinedkoda.kisel/config/Kisel/Kisel.conf",
    ]
    gen_all: dict[str, str] = {}
    env_all: dict[str, str] = {}
    dirs: list[Path] = []
    for conf in conf_paths:
        if not conf.is_file():
            continue
        found = True
        gen, env = _read_qsettings(conf)
        gen_all.update(gen)
        env_all.update(env)
        for k, v in gen.items():
            if k.lower() in ("prefixesdir", "prefixdir", "prefixes_dir", "prefix_dir", "prefixpath") and v:
                p = Path(_expand(v))
                if p not in dirs:
                    dirs.append(p)
    # Also check Kisel's log ("PREFIX: …") in case the prefix folder was moved
    for log_ in (HOME / ".local/share/kisel/kisel.log",
                 HOME / ".var/app/io.github.seinedkoda.kisel/data/kisel/kisel.log"):
        try:
            text = log_.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        found = True
        for m in re.finditer(r'PREFIX:\s*"?([^"\n]+)"?', text):
            cand = Path(_expand(m.group(1))).parent
            if cand not in dirs:
                dirs.append(cand)
    for d in (HOME / ".local/share/kisel/prefixes",
              HOME / ".var/app/io.github.seinedkoda.kisel/data/kisel/prefixes"):
        if d.is_dir():
            found = True
            if d not in dirs:
                dirs.append(d)
    return found, dirs, gen_all, env_all


def _parse_kisel_exec(exec_val: str, prefix_roots: list[Path]) -> tuple[str, str]:
    """Parse a Kisel Exec= line or shell command -> (exe_path, prefix_path)."""
    try:
        tokens = shlex.split(exec_val)
    except ValueError:
        tokens = exec_val.split()
    tokens = [a for a in tokens if not re.fullmatch(r"%[a-zA-Z]", a) and a not in ("@@", "@@u", "--file-forwarding")]
    exe_path = ""
    prefix_path = ""
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("-p", "--prefix") and i + 1 < len(tokens):
            pv = _expand(tokens[i + 1])
            if os.path.isabs(pv):
                prefix_path = pv
            else:
                match = next((str(r / pv) for r in prefix_roots if (r / pv).is_dir()), "")
                prefix_path = match or (str(prefix_roots[0] / pv) if prefix_roots else pv)
            i += 2
            continue
        if tok.startswith("--prefix="):
            pv = _expand(tok.split("=", 1)[1])
            if os.path.isabs(pv):
                prefix_path = pv
            else:
                match = next((str(r / pv) for r in prefix_roots if (r / pv).is_dir()), "")
                prefix_path = match or (str(prefix_roots[0] / pv) if prefix_roots else pv)
            i += 1
            continue
        exp = _expand(tok)
        if exp.startswith("/") and Path(exp).name not in ("kisel", "flatpak", "env", "sh", "bash"):
            if exp.lower().endswith((".exe", ".bat", ".msi", ".lnk", ".appimage", ".sh")) or os.path.isfile(exp):
                exe_path = exp
        i += 1
    return exe_path, prefix_path


def _kisel_prefix_settings(prefix: Path, app_gen: dict[str, str], app_env: dict[str, str]) -> tuple[str, dict[str, str]]:
    p_gen, p_env = _read_qsettings(prefix / ".kisel" / "prefix.conf")
    merged_env = dict(app_env)
    merged_env.update(p_env)
    ct = p_gen.get("ct") or p_gen.get("compatTool") or app_gen.get("ct") or app_gen.get("compatTool") or ""
    return _resolve_proton_name(ct), merged_env


def kisel_prefixes() -> list[Path]:
    """All Wine/Proton prefixes inside Kisel's configured or default prefix folders."""
    _found, dirs, _gen, _env = _kisel_config()
    out: list[Path] = []
    seen: set[Path] = set()
    for d in dirs:
        if not d.is_dir():
            continue
        if _prefix_drive_c(d):
            rd = d.resolve()
            if rd not in seen:
                seen.add(rd)
                out.append(d)
            continue
        try:
            children = sorted(d.iterdir())
        except OSError:
            continue
        for p in children:
            if p.is_dir() and _prefix_drive_c(p):
                rd = p.resolve()
                if rd not in seen:
                    seen.add(rd)
                    out.append(p)
    return out


def import_kisel() -> ImportResult:
    """Import Kisel games directly via Proton (from both *.kisel.desktop shortcuts and Kisel prefixes)."""
    res = ImportResult("Kisel")
    found, prefix_roots, app_gen, app_env = _kisel_config()
    res.found = found
    seen_files: set[str] = set()
    seen_exes: set[str] = set()

    # 1) Desktop shortcuts created by Kisel (*.kisel.desktop)
    for d in _desktop_dirs():
        for f in sorted(d.glob("*.kisel.desktop")):
            if f.name in seen_files:
                continue
            seen_files.add(f.name)
            res.found = True
            e = _read_desktop(f)
            exec_val = e.get("Exec", "")
            exe, pfx = _parse_kisel_exec(exec_val, prefix_roots)
            if not exe:
                res.skipped.append(f"{f.name} (no start file)")
                continue
            proton, env = _kisel_prefix_settings(Path(pfx), app_gen, app_env) if pfx else (
                _resolve_proton_name(app_gen.get("ct", "")), dict(app_env))
            runner = _runner_for(exe, "windows")
            g = Game(
                name=e.get("Name") or f.name[:-len(".kisel.desktop")],
                runner=runner,
                exe=exe,
                workdir=str(Path(exe).parent),
                env=env,
                proton=proton if runner == "proton" else "",
                prefix=pfx if runner != "native" else "",
                image=_image_from_icon(e.get("Icon", "")),
                source=f"kisel:{f.name}",
            )
            seen_exes.add(os.path.realpath(exe))
            res.games.append(g)

    # 2) Games installed inside Kisel's prefixes (including custom moved prefixesDir)
    for prefix in kisel_prefixes():
        res.found = True
        dc = _prefix_drive_c(prefix)
        if not dc:
            continue
        proton, env = _kisel_prefix_settings(prefix, app_gen, app_env)
        for exe in windows_games_in(dc):
            rp = os.path.realpath(exe)
            if rp in seen_exes:
                continue
            seen_exes.add(rp)
            res.games.append(Game(
                name=_nice_name(exe, dc),
                runner="proton",
                exe=exe,
                workdir=str(Path(exe).parent),
                env=dict(env),
                proton=proton,
                prefix=str(prefix),
                source=f"kisel:{exe}",
            ))
    return res


# =========================================================================== Xodus Nexus
def _find_nexus_binary() -> str:
    for name in ("nexus-launcher", "xodus-nexus"):
        w = shutil.which(name)
        if w:
            return w
    for cand in (
        HOME / "Applications/Nexus-Launcher.AppImage",
        HOME / "Applications/Xodus-Nexus.AppImage",
        HOME / ".local/bin/nexus-launcher",
        HOME / ".local/bin/xodus-nexus",
        HOME / ".local/share/xodus-nexus/Nexus-Launcher.AppImage",
    ):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return ""


def import_nexus() -> ImportResult:
    res = ImportResult("Xodus Nexus")
    jobs = []
    seen_ids: set[str] = set()
    nexus_bin = _find_nexus_binary()
    for prof in (HOME / ".config/xodus-nexus",
                 HOME / ".config/Nexus Launcher",
                 HOME / ".var/app/org.xodusgaming.nexus/config/xodus-nexus"):
        state = _json(prof / "launcher-state.json")
        if state is None:
            continue
        res.found = True
        entry = prof / "shortcuts" / "launch-game"
        for e in state.get("games") or []:
            if not isinstance(e, dict):
                continue
            gid, title = str(e.get("id") or "").strip(), (e.get("title") or "").strip()
            if not gid or gid in seen_ids:
                continue
            if e.get("installState") not in ("ready", "imported", None, ""):
                res.skipped.append(f"{title or gid} (not fully installed)")
                continue
            install_path = _expand(str(e.get("path") or ""))
            direct_exe = _win_rel(install_path, str(e.get("executable") or "")) if install_path and e.get("executable") else ""
            if entry.exists():
                g = Game(name=title or gid, runner="command",
                         exe=f"/bin/sh {shlex.quote(str(entry))} {shlex.quote(gid)}",
                         workdir=install_path, source=f"nexus:{gid}")
            elif direct_exe and os.path.exists(direct_exe):
                g = Game(name=title or gid, runner=_runner_for(direct_exe, "windows"),
                         exe=direct_exe, args=str(e.get("launchArgs") or "").strip(),
                         workdir=str(Path(direct_exe).parent), source=f"nexus:{gid}")
            elif nexus_bin:
                g = Game(name=title or gid, runner="native", exe=nexus_bin,
                         args=f"--nexus-profile {shlex.quote(str(prof))} --launch-game {shlex.quote(gid)}",
                         workdir=install_path or str(prof), source=f"nexus:{gid}")
            else:
                res.skipped.append(f"{title or gid} (open Xodus Nexus once so it creates its launch helper)")
                continue
            seen_ids.add(gid)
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

_WALK_SKIP = {
    "node_modules", "steamapps", "compatdata", "drive_c", "prefixes", "proc", "sys", "dev",
    "__pycache__", "cache", ".cache", "Trash", "dosdevices", "shadercache",
    ".git", ".cargo", ".rustup", ".npm", ".mozilla", ".thunderbird", ".var", ".wine",
    "flatpak", "Steam", "VirtualBox VMs", ".venv", "venv",
}


def _mount_roots() -> list[Path]:
    """Return HOME plus mounted drives under /mnt, /media, and /run/media/<user>/*."""
    roots: list[Path] = [HOME]
    for base in (Path("/mnt"), Path("/media")):
        if base.is_dir():
            try:
                roots.extend(p for p in sorted(base.iterdir()) if p.is_dir())
            except OSError:
                pass
    rm = Path("/run/media")
    if rm.is_dir():
        try:
            for child in sorted(rm.iterdir()):
                if not child.is_dir():
                    continue
                # /run/media/<user>/<drive>
                subs = [p for p in sorted(child.iterdir()) if p.is_dir()]
                if subs:
                    roots.extend(subs)
                else:
                    roots.append(child)
        except OSError:
            pass
    out, seen = [], set()
    for r in roots:
        try:
            rr = r.resolve()
        except OSError:
            continue
        if rr not in seen:
            seen.add(rr)
            out.append(r)
    return out


def _is_recomp_settings(path: Path) -> bool:
    data = _json(path)
    return isinstance(data, dict) and ("AppListRepository" in data or "AppsPath" in data)


def _walk_recomp_dirs(max_depth: int = 5, per_root_limit: int = 15000) -> list[Path]:
    """Search HOME and every mounted drive (each with its own budget, so HOME never starves /mnt)."""
    out: list[Path] = []
    for root in _mount_roots():
        base_depth = len(root.parts)
        seen_dirs = 0
        for cur, dirs, files in os.walk(root):
            seen_dirs += 1
            if seen_dirs > per_root_limit:
                break
            cur_p = Path(cur)
            depth = len(cur_p.parts) - base_depth
            dirs[:] = [
                d for d in dirs
                if d not in _WALK_SKIP
                and not (d.startswith(".") and d not in (".local", ".config"))
                and depth < max_depth
            ]
            hit = any(_RECOMP_BIN.search(f) for f in files)
            if not hit and "settings.json" in files and _is_recomp_settings(cur_p / "settings.json"):
                hit = True
            if hit:
                out.append(cur_p)
    return out


def _recomp_dirs() -> list[Path]:
    """Folders of a (portable) GithubLauncher / N64RecompLauncher installation."""
    found: list[Path] = []
    # 1) Launchers referenced by desktop shortcuts ("… --run <name>")
    for d in _desktop_dirs():
        for f in d.glob("*.desktop"):
            ex = _read_desktop(f).get("Exec", "")
            try:
                parts = shlex.split(ex)
            except ValueError:
                continue
            if parts and _RECOMP_BIN.search(os.path.basename(parts[0])):
                found.append(Path(parts[0]).resolve().parent)
    # 2) Launchers referenced by Steam shortcuts ("Add to Steam")
    for vdf_ in HOME.glob(".local/share/Steam/userdata/*/config/shortcuts.vdf"):
        try:
            raw = vdf_.read_bytes()
        except OSError:
            continue
        for m in re.finditer(rb'"?([^"\x00]*(?:GithubLauncher|N64RecompLauncher|RecompLauncher)[^"\x00]*)"?\x00', raw, re.I):
            p = Path(m.group(1).decode(errors="replace").strip('"'))
            if p.is_file():
                found.append(p.parent)
    # 3) Standard config/data locations + walk HOME and every mounted drive
    for std in (HOME / ".config/GithubLauncher", HOME / ".config/N64RecompLauncher",
                HOME / ".config/RecompLauncher", HOME / ".local/share/GithubLauncher",
                HOME / ".local/share/RecompLauncher"):
        if std.is_dir():
            found.append(std)
    found.extend(_walk_recomp_dirs(max_depth=5))

    out, seen = [], set()
    for d in found:
        try:
            rd = d.resolve()
        except OSError:
            continue
        if rd not in seen and ((d / "settings.json").exists() or (d / "Apps").is_dir() or (d / "apps.json").exists()):
            seen.add(rd)
            out.append(d)
    return out


def _pick_executable(folder: Path) -> str:
    sel = folder / "selected_executable.txt"
    if sel.exists():
        p = _expand(sel.read_text(encoding="utf-8", errors="replace").strip())
        if p and os.path.exists(p):
            return p
    cands: list[Path] = []
    for pattern in ("*", "*/*", "*/*/*"):
        for p in folder.glob(pattern):
            if not p.is_file():
                continue
            low = p.name.lower()
            if p.suffix.lower() in (".so", ".txt", ".json", ".md", ".png", ".jpg", ".jpeg", ".ini", ".cfg",
                                    ".dll", ".dat", ".pak", ".bin", ".z64", ".n64", ".v64", ".rom", ".iso",
                                    ".zip", ".tar", ".gz", ".7z", ".log", ".toml", ".yaml", ".yml"):
                continue
            if _JUNK.search(low) or ".so." in low:
                continue
            try:
                head = p.open("rb").read(18)
            except OSError:
                continue
            if p.suffix.lower() == ".appimage":
                cands.append(p)
            elif head[:4] == b"\x7fELF" and len(head) >= 18:
                # ET_EXEC (2) or PIE ET_DYN (3); ignore shared libs (already filtered by .so/.so.)
                e_type = int.from_bytes(head[16:18], "little")
                if e_type in (2, 3) and (os.access(p, os.X_OK) or p.suffix == ""):
                    cands.append(p)
            elif p.suffix.lower() == ".exe":
                cands.append(p)
    # native before Windows, shallow before deep, larger (the game) before small helpers
    cands.sort(key=lambda p: (p.suffix.lower() == ".exe", len(p.relative_to(folder).parts),
                              -p.stat().st_size))
    return str(cands[0]) if cands else ""


def _resolve_recomp_apps_dir(base: Path, settings: dict) -> Path:
    raw = str(settings.get("AppsPath") or settings.get("appsPath") or settings.get("apps_path") or "").strip()
    if not raw:
        return base / "Apps"
    exp = _expand(raw)
    p = Path(exp)
    return p if p.is_absolute() else (base / p)


def _import_recomp_tauri(res: ImportResult, seen_exes: set[str]):
    """Also support elripalda/RecompLauncher (library.json with settings.library_dir / extra_libraries)."""
    cfg_files = [
        HOME / ".config/recomp-launcher/library.json",
        HOME / ".local/share/recomp-launcher/library.json",
        HOME / ".var/app/com.elripalda.RecompLauncher/config/recomp-launcher/library.json",
        HOME / ".var/app/com.elripalda.RecompLauncher/data/recomp-launcher/library.json",
    ]
    for lf in cfg_files:
        data = _json(lf)
        if not isinstance(data, dict):
            continue
        res.found = True
        installed = data.get("installed") or data.get("games") or []
        if isinstance(installed, dict):
            installed = list(installed.values())
        for e in installed:
            if not isinstance(e, dict):
                continue
            name = str(e.get("name") or e.get("title") or e.get("id") or "").strip()
            exe = _expand(str(e.get("executable") or e.get("exe") or e.get("binary") or ""))
            install_dir = _expand(str(e.get("install_dir") or e.get("path") or ""))
            if not exe and install_dir and os.path.isdir(install_dir):
                exe = _pick_executable(Path(install_dir))
            if not exe or not os.path.exists(exe):
                if name:
                    res.skipped.append(f"{name} (no start file)")
                continue
            rp = os.path.realpath(exe)
            if rp in seen_exes:
                continue
            seen_exes.add(rp)
            res.games.append(Game(
                name=name or Path(exe).stem,
                runner="proton" if exe.lower().endswith(".exe") else "native",
                exe=exe,
                workdir=str(Path(exe).parent),
                source=f"recomp:{e.get('id') or Path(exe).parent.name}",
            ))
        st = data.get("settings") or {}
        extra_dirs: list[Path] = []
        if st.get("library_dir"):
            extra_dirs.append(Path(_expand(str(st["library_dir"]))))
        for ed in st.get("extra_libraries") or []:
            if isinstance(ed, str) and ed:
                extra_dirs.append(Path(_expand(ed)))
        for lib_dir in extra_dirs:
            if not lib_dir.is_dir():
                continue
            for folder in sorted(p for p in lib_dir.iterdir() if p.is_dir()):
                exe = _pick_executable(folder)
                if not exe:
                    continue
                rp = os.path.realpath(exe)
                if rp in seen_exes:
                    continue
                seen_exes.add(rp)
                name = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", folder.name).replace("_", " ")
                res.games.append(Game(
                    name=name,
                    runner="proton" if exe.lower().endswith(".exe") else "native",
                    exe=exe,
                    workdir=str(Path(exe).parent),
                    source=f"recomp:{folder.name}",
                ))


def import_recomp() -> ImportResult:
    res = ImportResult("Recomp Launcher")
    seen_exes: set[str] = set()
    for d in _recomp_dirs():
        res.found = True
        settings = _json(d / "settings.json") or {}
        apps_dir = _resolve_recomp_apps_dir(d, settings)
        log.info("Recomp Launcher: %s (apps: %s)", d, apps_dir)
        names = {}
        for e in ((_json(d / "apps.json") or {}).get("apps") or []):
            if isinstance(e, dict) and e.get("folderName"):
                names[e["folderName"]] = e.get("name") or e["folderName"]
        if not apps_dir.is_dir():
            continue
        for folder in sorted(p for p in apps_dir.iterdir() if p.is_dir()):
            exe = _pick_executable(folder)
            name = names.get(folder.name) or re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", folder.name).replace("_", " ")
            if not exe:
                res.skipped.append(f"{name} (no start file – not downloaded yet?)")
                continue
            rp = os.path.realpath(exe)
            if rp in seen_exes:
                continue
            seen_exes.add(rp)
            g = Game(name=name, runner="proton" if exe.lower().endswith(".exe") else "native", exe=exe,
                     workdir=str(Path(exe).parent), source=f"recomp:{folder.name}")
            icons = d / "Cache" / "Icons"
            if icons.is_dir():
                hit = next((p for p in icons.glob(f"{folder.name}*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")), None)
                if hit:
                    g.image = str(hit)
            res.games.append(g)
    _import_recomp_tauri(res, seen_exes)
    return res


def import_folder(folder: str) -> ImportResult:
    """Import from a folder the user picked: a Recomp/GitHub Launcher folder, its apps folder,
    a Kisel root or prefix folder, a single Wine/Proton prefix, a folder of games (one per subfolder)
    or a single game folder."""
    d = Path(_expand(folder))
    res = ImportResult(d.name or str(d), found=True)
    if not d.is_dir():
        return res
    recomp_names: dict[str, str] = {}
    recomp_icons: Path | None = None
    settings = _json(d / "settings.json")
    if isinstance(settings, dict) and ("AppListRepository" in settings or "AppsPath" in settings):
        for e in ((_json(d / "apps.json") or {}).get("apps") or []):
            if isinstance(e, dict) and e.get("folderName"):
                recomp_names[e["folderName"]] = e.get("name") or e["folderName"]
        if (d / "Cache" / "Icons").is_dir():
            recomp_icons = d / "Cache" / "Icons"
        apps = _resolve_recomp_apps_dir(d, settings)
        if apps.is_dir():
            d = apps
    elif (d / "Apps").is_dir() and (d / "apps.json").is_file():
        for e in ((_json(d / "apps.json") or {}).get("apps") or []):
            if isinstance(e, dict) and e.get("folderName"):
                recomp_names[e["folderName"]] = e.get("name") or e["folderName"]
        if (d / "Cache" / "Icons").is_dir():
            recomp_icons = d / "Cache" / "Icons"
        d = d / "Apps"
    elif (d / "prefixes").is_dir() and any(_prefix_drive_c(p) for p in (d / "prefixes").iterdir() if p.is_dir()):
        # User picked Kisel's root folder (e.g. /mnt/Videos/Kisel) instead of /mnt/Videos/Kisel/prefixes
        d = d / "prefixes"

    prefixes = [p for p in sorted(d.iterdir()) if p.is_dir() and _prefix_drive_c(p)]
    if _prefix_drive_c(d):
        prefixes = [d]
    if prefixes:
        _found, _dirs, app_gen, app_env = _kisel_config()
        for prefix in prefixes:
            dc = _prefix_drive_c(prefix)
            if not dc:
                continue
            proton, env = _kisel_prefix_settings(prefix, app_gen, app_env)
            for exe in windows_games_in(dc):
                name = _nice_name(exe, dc)
                res.games.append(Game(
                    name=name,
                    runner="proton",
                    exe=exe,
                    prefix=str(prefix),
                    proton=proton,
                    env=dict(env),
                    workdir=str(Path(exe).parent),
                    source=f"folder:{exe}",
                ))
        return res

    # Direct standalone AppImages / game binaries directly inside d
    seen_exes: set[str] = set()
    for f in sorted(p for p in d.iterdir() if p.is_file()):
        if f.suffix.lower() == ".appimage" and not _JUNK.search(f.name):
            rp = os.path.realpath(str(f))
            seen_exes.add(rp)
            name = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", f.stem).replace("_", " ")
            res.games.append(Game(name=name, runner="native", exe=str(f),
                                  workdir=str(d), source=f"folder:{f}"))

    subs = sorted(p for p in d.iterdir() if p.is_dir() and not p.name.startswith(".") and p.name not in _WALK_SKIP)
    for sub in subs:
        exe = _pick_executable(sub)
        name = recomp_names.get(sub.name) or re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", sub.name).replace("_", " ")
        if not exe:
            res.skipped.append(f"{name} (no start file)")
            continue
        rp = os.path.realpath(exe)
        if rp in seen_exes:
            continue
        seen_exes.add(rp)
        img = ""
        if recomp_icons:
            hit = next((p for p in recomp_icons.glob(f"{sub.name}*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")), None)
            if hit:
                img = str(hit)
        res.games.append(Game(name=name, runner="proton" if exe.lower().endswith(".exe") else "native",
                              exe=exe, workdir=str(Path(exe).parent), image=img, source=f"folder:{sub}"))
    # If user selected a single game folder directly (no game subfolders found)
    if not res.games:
        exe = _pick_executable(d)
        if exe:
            name = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", d.name).replace("_", " ")
            res.games.append(Game(name=name, runner="proton" if exe.lower().endswith(".exe") else "native",
                                  exe=exe, workdir=str(Path(exe).parent), source=f"folder:{d}"))
            res.skipped.clear()
    return res


# =========================================================================== auto-unwrap legacy 0.9.0/0.9.1 wrappers
def resolve_direct_launch(game: Game) -> Game | None:
    """Convert legacy 0.9.0/0.9.1 wrapper entries (`faugus-launcher --game <id>` or `kisel -p <pfx> <exe>`)
    to direct Proton/native launches so Steam's Donor AppID and overlay attach properly."""
    if game.runner != "command":
        return None
    cmd = (game.exe or "").strip()
    if not cmd:
        return None
    try:
        tokens = shlex.split(cmd)
    except ValueError:
        tokens = cmd.split()

    # 1) Faugus wrapper: faugus-launcher --game <gid>
    if "faugus-launcher" in cmd and "--game" in tokens:
        idx = tokens.index("--game")
        gid = tokens[idx + 1] if idx + 1 < len(tokens) else ""
        if not gid and game.source.startswith("faugus:"):
            gid = game.source.split(":", 1)[1]
        if gid:
            for gj, base in _faugus_files():
                entries = _json(gj)
                if not isinstance(entries, list):
                    continue
                for e in entries:
                    if isinstance(e, dict) and str(e.get("gameid") or "") == gid:
                        direct, _skip = _faugus_game_from_entry(e, base)
                        if direct:
                            direct.id = game.id
                            direct.favorite = game.favorite
                            direct.hidden = game.hidden
                            direct.last_played = game.last_played
                            if game.image and not direct.image:
                                direct.image = game.image
                            return direct
        return None

    # 2) Kisel wrapper: kisel -p <prefix> <exe> (or flatpak run io.github.seinedkoda.kisel ...)
    if re.search(r"(^|/| )(kisel|io\.github\.seinedkoda\.kisel)(\s|$)", cmd):
        _found, prefix_roots, app_gen, app_env = _kisel_config()
        exe, pfx = _parse_kisel_exec(cmd, prefix_roots)
        if exe:
            proton, env = _kisel_prefix_settings(Path(pfx), app_gen, app_env) if pfx else (
                _resolve_proton_name(app_gen.get("ct", "")), dict(app_env))
            runner = _runner_for(exe, "windows")
            merged_env = dict(env)
            merged_env.update(game.env or {})
            return Game(
                name=game.name,
                runner=runner,
                exe=exe,
                args=game.args,
                workdir=str(Path(exe).parent),
                env=merged_env,
                proton=proton if runner == "proton" else "",
                prefix=pfx if runner != "native" else "",
                source=game.source,
                image=game.image,
                favorite=game.favorite,
                hidden=game.hidden,
                last_played=game.last_played,
                id=game.id,
            )
    return None


def upgrade_wrapped_games(games: list[Game]) -> int:
    """In-place upgrade of saved 0.9.0/0.9.1 Faugus/Kisel wrapper entries to direct Proton launches."""
    changed = 0
    for i, g in enumerate(games):
        direct = resolve_direct_launch(g)
        if direct:
            games[i] = direct
            changed += 1
    return changed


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
    fresh: set[int] = set()
    for g in new:
        old = by_src.get(g.source)
        if old and id(old) in fresh and old.exe != g.exe:
            old = None                    # two different games of this import share a source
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
            fresh.add(id(g))
            by_src[g.source] = g          # the same game again (e.g. native + Flatpak launcher)
            added += 1
    return added, updated
