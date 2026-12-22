"""Everything we can learn about the local Steam installation from disk."""
from __future__ import annotations

import glob
import logging
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import vdf
from .vdf import iget, ipath
from .i18n import _

log = logging.getLogger("rpt")
STEAMID64_BASE = 76561197960265728
RPT_CATEGORY = "category_44"  # "Remote Play Together" store category

# App ids that are tools/runtimes and never interesting as games
TOOL_APPIDS = {
    228980,   # Steamworks Common Redistributables
    1070560,  # Steam Linux Runtime 1.0 (scout)
    1391110,  # Steam Linux Runtime 2.0 (soldier)
    1628350,  # Steam Linux Runtime 3.0 (sniper)
    4183110,  # Steam Linux Runtime 4.0
    1493710,  # Proton Experimental
    2180100,  # Proton Hotfix
    1826330,  # Proton EasyAntiCheat Runtime
    1161040,  # Proton BattlEye Runtime
    250820,   # SteamVR
}
def _names_file() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return Path(base) / "rpt-anywhere" / "app-names.json"


def _load_names() -> dict:
    import json
    try:
        return json.loads(_names_file().read_text())
    except Exception:
        return {}


def _save_names(names: dict) -> None:
    import json
    try:
        f = _names_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(names, ensure_ascii=False, indent=0, sort_keys=True))
        tmp.replace(f)
    except OSError:
        pass


def _placeholder(name: str, appid: int) -> bool:
    """Names Steam writes when it lacks app data: "appid_123", "App 123", ""."""
    n = (name or "").strip().lower()
    return not n or n in (f"appid_{appid}", f"app {appid}", str(appid))


_TOOL_NAME = re.compile(r"^(proton|steam linux runtime|steamworks common)", re.I)


# --------------------------------------------------------------------------- #
@dataclass
class SteamApp:
    appid: int
    name: str
    installdir: str
    library: Path            # .../steamapps
    rpt: bool | None = None  # supports Remote Play Together (None = unknown)
    app_type: str = ""
    launch: list[dict] = field(default_factory=list)
    installed: bool = True

    @property
    def path(self) -> Path:
        return self.library / "common" / self.installdir

    @property
    def compatdata(self) -> Path:
        return self.library / "compatdata" / str(self.appid)


@dataclass
class ProtonTool:
    name: str
    path: Path
    internal: str = ""        # name Steam uses in CompatToolMapping
    runtime_appid: int | None = None

    @property
    def script(self) -> Path:
        return self.path / "proton"


def proton_from_dir(path: str) -> "ProtonTool | None":
    """A Proton build in any folder (e.g. Heroic's or Lutris' own GE-Proton)."""
    d = Path(os.path.expanduser(path))
    if d.name == "proton" and d.is_file():
        d = d.parent
    if not (d / "proton").is_file():
        return None
    rt = None
    tm = d / "toolmanifest.vdf"
    if tm.exists():
        try:
            rt = int(ipath(vdf.load(tm), "manifest", "require_tool_appid", default=0)) or None
        except Exception:
            pass
    return ProtonTool(d.name, d, str(d), rt)


@dataclass
class Shortcut:
    appid: int
    name: str
    exe: str
    start_dir: str
    launch_options: str
    icon: str


# --------------------------------------------------------------------------- #
class Steam:
    """Facade over one Steam installation."""

    CANDIDATE_ROOTS = [
        "~/.steam/steam",
        "~/.steam/root",
        "~/.local/share/Steam",
        "~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
        "~/snap/steam/common/.local/share/Steam",
    ]

    def __init__(self, root: str | os.PathLike | None = None):
        self.root = Path(root).expanduser() if root else self.find_root()
        self._appinfo_cache: dict[int, dict] | None = None

    # ---------------------------------------------------------------- basics
    @classmethod
    def find_root(cls) -> Path | None:
        env = os.environ.get("RPTA_STEAM_ROOT")
        if env and Path(env).expanduser().is_dir():
            return Path(env).expanduser()
        seen = set()
        for c in cls.CANDIDATE_ROOTS:
            p = Path(c).expanduser()
            try:
                rp = p.resolve()
            except OSError:
                continue
            if rp in seen:
                continue
            seen.add(rp)
            if (p / "steamapps").is_dir():
                return rp
        return None

    @property
    def ok(self) -> bool:
        return self.root is not None and (self.root / "steamapps").is_dir()

    @property
    def is_flatpak(self) -> bool:
        return self.root is not None and ".var/app/com.valvesoftware.Steam" in str(self.root)

    def libraries(self) -> list[Path]:
        if not self.ok:
            return []
        libs = [self.root / "steamapps"]
        lf = self.root / "steamapps" / "libraryfolders.vdf"
        if lf.exists():
            data = iget(vdf.load(lf), "libraryfolders", {})
            for _k, v in data.items():
                p = iget(v, "path") if isinstance(v, dict) else v
                if isinstance(p, str):
                    sp = Path(p) / "steamapps"
                    if sp.is_dir() and sp.resolve() not in [l.resolve() for l in libs]:
                        libs.append(sp)
        return libs

    # ---------------------------------------------------------------- apps
    def installed_apps(self, with_details: bool = True) -> list[SteamApp]:
        apps: dict[int, SteamApp] = {}
        for lib in self.libraries():
            for acf in lib.glob("appmanifest_*.acf"):
                try:
                    st = iget(vdf.load(acf), "AppState", {})
                    appid = int(iget(st, "appid", 0))
                except Exception:
                    continue
                name = iget(st, "name", f"App {appid}")
                if not appid or appid in TOOL_APPIDS or _TOOL_NAME.match(name):
                    continue
                apps[appid] = SteamApp(appid, name, iget(st, "installdir", ""), lib)
        names = _load_names()
        learned = False
        for appid, app in apps.items():         # Steam writes placeholders like "appid_1330890"
            if not _placeholder(app.name, appid):
                if names.get(str(appid)) != app.name:
                    names[str(appid)] = app.name
                    learned = True
            elif names.get(str(appid)):
                app.name = names[str(appid)]
        if with_details and apps:
            info = self.appinfo(set(apps))
            for appid, app in list(apps.items()):
                kv = iget(info.get(appid, {}), "appinfo", {})
                common = iget(kv, "common", {})
                real = str(iget(common, "name", "") or "").strip()
                if real and not _placeholder(real, appid):
                    if names.get(str(appid)) != real:
                        names[str(appid)] = real
                        learned = True
                    if _placeholder(app.name, appid):
                        app.name = real
                if common:
                    app.app_type = str(iget(common, "type", "")).lower()
                    cats = iget(common, "category", {}) or {}
                    app.rpt = str(iget(cats, RPT_CATEGORY, "0")) == "1"
                    if app.app_type in ("tool", "config", "music", "video", "dlc"):
                        del apps[appid]
                        continue
                launch = ipath(kv, "config", "launch", default={}) or {}
                app.launch = [v for _k, v in sorted(launch.items(), key=lambda kv_: _intkey(kv_[0]))
                              if isinstance(v, dict)]
        if learned:
            _save_names(names)
        return sorted(apps.values(), key=lambda a: a.name.lower())

    def rpt_apps_known(self, exclude: set[int]) -> list[SteamApp]:
        """Games with Remote Play Together in Steam's app cache that aren't installed.
        Steam caches the app info of every game in the library, plus some others – the
        caller narrows it to owned games (Steam IPC: BIsSubscribedApp)."""
        ids: set[int] = set()
        files = self.appinfo_files()
        for f in files:
            try:
                hit = vdf.appinfo_ids_with_key(f, RPT_CATEGORY)
            except Exception as e:      # noqa: BLE001
                log.warning("appinfo scan %s: %s", f.name, e)
                continue
            if hit is None:
                return []               # unknown format: too slow to parse everything
            ids |= hit
        ids -= exclude
        if not ids:
            return []
        out = []
        for appid, raw in self.appinfo(ids).items():
            kv = iget(raw, "appinfo", {})
            common = iget(kv, "common", {})
            if str(iget(common, "type", "")).lower() != "game":
                continue
            cats = iget(common, "category", {}) or {}
            if str(iget(cats, RPT_CATEGORY, "0")) != "1":
                continue
            name = str(iget(common, "name", "") or f"App {appid}")
            launch = ipath(kv, "config", "launch", default={}) or {}
            app = SteamApp(appid, name, "", Path(), rpt=True, app_type="game", installed=False,
                           launch=[v for _k, v in sorted(launch.items(), key=lambda kv_: _intkey(kv_[0]))
                                   if isinstance(v, dict)])
            out.append(app)
        return sorted(out, key=lambda a: a.name.lower())

    def appinfo_files(self) -> list[Path]:
        """Steam's app info cache: one appinfo.vdf, or (newer clients) a folder of shards
        appcache/appinfo/appinfo_00.vdf … appinfo_ff.vdf."""
        if not self.root:
            return []
        cache = self.root / "appcache"
        files = []
        if (cache / "appinfo.vdf").is_file():
            files.append(cache / "appinfo.vdf")
        if (cache / "appinfo").is_dir():
            files += sorted((cache / "appinfo").glob("appinfo*.vdf"))
        return files

    def appinfo(self, wanted: set[int]) -> dict[int, dict]:
        files = self.appinfo_files()
        if not files:
            log.warning(_('Steams App-Cache (appinfo) nicht gefunden'))
            return {}
        info: dict[int, dict] = {}
        errors = []
        for f in files:
            rest = set(wanted) - set(info)
            if not rest:
                break
            try:
                info.update(vdf.read_appinfo(f, rest))
            except Exception as e:
                errors.append(f"{f.name}: {e}")
        if errors:
            log.error(_('appinfo: %d Datei(en) nicht lesbar, z. B. %s'), len(errors), errors[0])
        log.info(_('appinfo (%d Datei(en)): %d von %d Spielen gelesen'), len(files), len(info),
                 len(wanted))
        return info

    # ---------------------------------------------------------------- proton
    def proton_tools(self) -> list[ProtonTool]:
        tools: list[ProtonTool] = []
        if not self.ok:
            return tools
        dirs = []
        for lib in self.libraries():
            dirs += [Path(p) for p in glob.glob(str(lib / "common" / "Proton*"))]
        for base in (self.root / "compatibilitytools.d",
                     Path("~/.steam/root/compatibilitytools.d").expanduser(),
                     Path("/usr/share/steam/compatibilitytools.d")):
            if base.is_dir():
                dirs += [p for p in base.iterdir() if p.is_dir()]
        seen = set()
        for d in dirs:
            if not (d / "proton").exists():
                continue
            rd = d.resolve()
            if rd in seen:
                continue
            seen.add(rd)
            internal = d.name
            cvdf = d / "compatibilitytool.vdf"
            if cvdf.exists():
                try:
                    ct = ipath(vdf.load(cvdf), "compatibilitytools", "compat_tools", default={})
                    if ct:
                        internal = next(iter(ct))
                except Exception:
                    pass
            else:  # official Proton: "Proton 9.0" -> proton_9, Experimental -> proton_experimental
                # (a minor version other than 0 is part of it: "Proton 6.3" -> proton_63)
                m = re.match(r"Proton (\d+)(?:\.(\d+))?", d.name)
                minor = m.group(2) if m and m.group(2) and int(m.group(2)) else ""
                internal = f"proton_{m.group(1)}{minor}" if m else d.name.lower().replace(" - ", "_").replace(" ", "_")
            rt = None
            tm = d / "toolmanifest.vdf"
            if tm.exists():
                try:
                    rt = int(ipath(vdf.load(tm), "manifest", "require_tool_appid", default=0)) or None
                except Exception:
                    pass
            tools.append(ProtonTool(d.name, d, internal, rt))
        tools.sort(key=_proton_sort_key, reverse=True)
        return tools

    def runtime_entry_point(self, runtime_appid: int | None) -> Path | None:
        """Entry point of the Steam Linux Runtime a compatibility tool requires.
        Looked up via the runtime's appmanifest, so new runtimes (e.g. 4183110,
        used by Proton-CachyOS "slr" builds) are found as well."""
        if not runtime_appid:
            return None
        dirs: list[str] = []
        for lib in self.libraries():
            acf = lib / f"appmanifest_{runtime_appid}.acf"
            if acf.exists():
                try:
                    d = iget(iget(vdf.load(acf), "AppState", {}), "installdir", "")
                    if d:
                        dirs.append(str(lib / "common" / d))
                except Exception:
                    pass
        names = {1628350: "SteamLinuxRuntime_sniper", 1391110: "SteamLinuxRuntime_soldier",
                 4183110: "SteamLinuxRuntime_4"}
        if runtime_appid in names:
            dirs += [str(lib / "common" / names[runtime_appid]) for lib in self.libraries()]
        for d in dirs:
            ep = resolve_ci(d, "_v2-entry-point") if Path(d).is_dir() else None
            if ep and Path(ep).exists():
                return Path(ep)
        return None

    def compat_tool_for(self, appid: int) -> str | None:
        cfg = self.root / "config" / "config.vdf" if self.root else None
        if not cfg or not cfg.exists():
            return None
        try:
            m = ipath(vdf.load(cfg), "InstallConfigStore", "Software", "Valve", "Steam",
                      "CompatToolMapping", default={})
        except Exception:
            return None
        for key in (str(appid), "0"):
            name = iget(iget(m, key, {}), "name")
            if name:
                return name
        return None

    def forced_tools(self) -> dict[str, str]:
        """Per-game compatibility tool chosen in Steam (Properties → Compatibility)."""
        cfg = self.root / "config" / "config.vdf" if self.root else None
        if not cfg or not cfg.exists():
            return {}
        try:
            m = ipath(vdf.load(cfg), "InstallConfigStore", "Software", "Valve", "Steam",
                      "CompatToolMapping", default={})
        except Exception:
            return {}
        out = {}
        for k, v in (m or {}).items():
            name = iget(v, "name") if isinstance(v, dict) else ""
            if name and str(k) != "0":
                out[str(k)] = name
        return out

    def is_native(self, app: SteamApp, forced: dict[str, str] | None = None) -> bool | None:
        """True if Steam runs the game as a Linux build (has a Linux launch entry and no
        Proton forced for it). None if unknown (no appinfo)."""
        if not app.launch:
            return None
        if not any("linux" in str(ipath(e, "config", "oslist", default="") or "").lower()
                   for e in app.launch if iget(e, "executable")):
            return False
        forced = self.forced_tools() if forced is None else forced
        tool = forced.get(str(app.appid), "")
        return not tool or tool.lower().startswith("steamlinuxruntime")

    def proton_by_name(self, name: str | None) -> ProtonTool | None:
        tools = self.proton_tools()
        if name:
            for t in tools:
                if name in (t.internal, t.name, str(t.path)):
                    return t
            ext = proton_from_dir(name) if "/" in name else None   # outside Steam (Heroic, Lutris)
            if ext:
                return ext
        return tools[0] if tools else None

    # ---------------------------------------------------------------- user
    def users(self) -> list[dict]:
        out = []
        lu = self.root / "config" / "loginusers.vdf" if self.root else None
        if lu and lu.exists():
            for sid, info in iget(vdf.load(lu), "users", {}).items():
                try:
                    sid64 = int(sid)
                except ValueError:
                    continue
                out.append({
                    "steamid": sid64,
                    "accountid": sid64 - STEAMID64_BASE,
                    "persona": iget(info, "PersonaName", ""),
                    "recent": str(iget(info, "MostRecent", "0")) == "1",
                    "timestamp": int(iget(info, "Timestamp", 0) or 0),
                })
        out.sort(key=lambda u: (u["recent"], u["timestamp"]), reverse=True)
        if not out and self.root and (self.root / "userdata").is_dir():
            for d in (self.root / "userdata").iterdir():
                if d.name.isdigit() and d.name != "0":
                    out.append({"steamid": int(d.name) + STEAMID64_BASE, "accountid": int(d.name),
                                "persona": "", "recent": False, "timestamp": 0})
        return out

    def current_user(self) -> dict | None:
        u = self.users()
        return u[0] if u else None

    def userdata(self, accountid: int | None = None) -> Path | None:
        if accountid is None:
            u = self.current_user()
            if not u:
                return None
            accountid = u["accountid"]
        p = self.root / "userdata" / str(accountid)
        return p if p.is_dir() else None

    def shortcuts(self) -> list[Shortcut]:
        ud = self.userdata()
        f = ud / "config" / "shortcuts.vdf" if ud else None
        if (not f or not f.exists()) and self.root and (self.root / "userdata").is_dir():
            cands = sorted(
                (self.root / "userdata").glob("*/config/shortcuts.vdf"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            f = cands[0] if cands else None
        if not f or not f.exists():
            return []
        try:
            data, _unused = vdf.parse_binary(f.read_bytes())
        except Exception:
            return []
        out = []
        for _k, s in iget(data, "shortcuts", {}).items():
            if not isinstance(s, dict):
                continue
            appid = int(iget(s, "appid", 0)) & 0xFFFFFFFF
            out.append(Shortcut(appid, iget(s, "AppName", "") or iget(s, "appname", ""),
                                str(iget(s, "Exe", "")).strip('"'),
                                str(iget(s, "StartDir", "")).strip('"'),
                                iget(s, "LaunchOptions", ""), iget(s, "icon", "")))
        return out

    # ---------------------------------------------------------------- own shortcut
    SHORTCUT_NAME = "RPT Anywhere"
    SHORTCUT_ARG = "--donor"

    def own_shortcut(self) -> Shortcut | None:
        """The non-Steam shortcut through which Steam starts RPT Anywhere's agent
        (external games and screen sharing run inside it)."""
        for sc in self.shortcuts():
            if "rpt-anywhere" in sc.exe and self.SHORTCUT_ARG in (sc.launch_options or ""):
                return sc
        return None

    @staticmethod
    def shortcut_gameid(appid: int) -> int:
        """64-bit game ID for steam://rungameid/ of a non-Steam shortcut."""
        return ((appid & 0xFFFFFFFF) << 32) | 0x02000000

    def add_own_shortcut(self, exe: str, icon: str = "") -> int:
        """Append the RPT Anywhere shortcut to shortcuts.vdf (Steam must not be running,
        it would overwrite the file). Existing entries stay byte for byte; a backup is
        written first. Returns the shortcut's AppID."""
        import binascii
        import struct
        if self.is_running():
            raise RuntimeError(_("Steam muss dafür beendet sein."))
        ud = self.userdata()
        if not ud:
            raise RuntimeError(_("Kein Steam-Benutzer gefunden."))
        f = ud / "config" / "shortcuts.vdf"
        exe_q = f'"{exe}"'
        appid = (binascii.crc32((exe_q + self.SHORTCUT_NAME).encode()) & 0xFFFFFFFF) | 0x80000000

        def st(k, v):
            return b"\x01" + k.encode() + b"\0" + v.encode() + b"\0"

        def num(k, v):
            return b"\x02" + k.encode() + b"\0" + struct.pack("<I", v & 0xFFFFFFFF)

        body = (num("appid", appid) + st("AppName", self.SHORTCUT_NAME) + st("Exe", exe_q)
                + st("StartDir", f'"{Path(exe).parent}"') + st("icon", icon) + st("ShortcutPath", "")
                + st("LaunchOptions", self.SHORTCUT_ARG) + num("IsHidden", 0)
                + num("AllowDesktopConfig", 1) + num("AllowOverlay", 1) + num("OpenVR", 0)
                + num("Devkit", 0) + st("DevkitGameID", "") + num("DevkitOverrideAppID", 0)
                + num("LastPlayTime", 0) + st("FlatpakAppID", "") + b"\x00tags\x00\x08")
        if f.exists():
            raw = f.read_bytes()
            data, _unused = vdf.parse_binary(raw)
            items = iget(data, "shortcuts", {}) or {}
            for s_ in items.values():
                if isinstance(s_, dict) and "rpt-anywhere" in str(iget(s_, "Exe", "")) \
                        and self.SHORTCUT_ARG in str(iget(s_, "LaunchOptions", "")):
                    return int(iget(s_, "appid", 0)) & 0xFFFFFFFF      # already there
            idx = max([int(k) for k in items if str(k).isdigit()] + [-1]) + 1
            if not raw.endswith(b"\x08\x08"):
                raise RuntimeError(_("shortcuts.vdf hat ein unerwartetes Format – nichts verändert."))
            backup = f.with_name(f"shortcuts.vdf.rpta-backup-{int(__import__('time').time())}")
            backup.write_bytes(raw)
            new = raw[:-2] + b"\x00" + str(idx).encode() + b"\0" + body + b"\x08" + b"\x08\x08"
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            new = b"\x00shortcuts\x00" + b"\x000\x00" + body + b"\x08" + b"\x08\x08"
        tmp = f.with_suffix(".rpta-tmp")
        tmp.write_bytes(new)
        check, _unused = vdf.parse_binary(new)                  # must still parse
        if not any(isinstance(v, dict) and (int(iget(v, "appid", 0)) & 0xFFFFFFFF) == appid
                   for v in (iget(check, "shortcuts", {}) or {}).values()):
            tmp.unlink(missing_ok=True)
            raise RuntimeError(_("Prüfung der neuen shortcuts.vdf fehlgeschlagen – nichts verändert."))
        tmp.replace(f)
        return appid

    # ---------------------------------------------------------------- launch options
    def _localconfig(self) -> Path | None:
        ud = self.userdata()
        p = ud / "config" / "localconfig.vdf" if ud else None
        return p if p and p.exists() else None

    def get_launch_options(self, appid: int) -> str | None:
        lc = self._localconfig()
        if not lc:
            return None
        apps = ipath(vdf.load(lc), "UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
        return iget(iget(apps, str(appid), {}), "LaunchOptions")

    def set_launch_options(self, appid: int, value: str) -> Path:
        """Write launch options for *appid*. Steam must be closed. Returns backup path."""
        if self.is_running():
            raise RuntimeError(_('Steam läuft noch – bitte Steam komplett beenden.'))
        lc = self._localconfig()
        if not lc:
            raise FileNotFoundError(_('localconfig.vdf nicht gefunden'))
        backup = lc.with_name(f"localconfig.vdf.rpta-backup-{int(time.time())}")
        shutil.copy2(lc, backup)
        raw = lc.read_bytes()
        text = raw.decode("utf-8", "surrogateescape")
        new = vdf.set_text_value(text, ["UserLocalConfigStore", "Software", "Valve", "Steam",
                                        "apps", str(appid)], "LaunchOptions", value)
        # safety: the result must parse and contain our value
        check = vdf.ipath(vdf.loads(new), "UserLocalConfigStore", "Software", "Valve", "Steam",
                          "apps", str(appid), "LaunchOptions")
        if check != value:
            raise RuntimeError(_('Prüfung fehlgeschlagen – localconfig.vdf wurde nicht verändert.'))
        tmp = lc.with_suffix(".rpta-tmp")
        tmp.write_bytes(new.encode("utf-8", "surrogateescape"))
        os.replace(tmp, lc)
        log.info(_('Startoption für %s gesetzt (nur diese Zeile geändert), Backup: %s'), appid, backup)
        return backup

    # ---------------------------------------------------------------- images
    def header_image(self, appid: int) -> Path | None:
        if not self.root:
            return None
        lc = self.root / "appcache" / "librarycache"
        for p in (lc / f"{appid}_header.jpg", lc / str(appid) / "header.jpg"):
            if p.exists():
                return p
        d = lc / str(appid)
        if d.is_dir():  # new layout: librarycache/<appid>/<hash>/header.jpg
            hits = list(d.glob("*/header.jpg")) or list(d.glob("**/library_header*.jpg"))
            if hits:
                return hits[0]
        ud = self.userdata()
        if ud:
            for ext in ("png", "jpg"):
                g = ud / "config" / "grid" / f"{appid}.{ext}"
                if g.exists():
                    return g
        return None

    @staticmethod
    def header_url(appid: int) -> str:
        return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg"

    # ---------------------------------------------------------------- process
    def client_branch(self) -> str:
        """Steam client branch: "" for stable, else the beta name (e.g. "publicbeta")."""
        if not self.root:
            return ""
        try:
            return (self.root / "package" / "beta").read_text().strip()
        except OSError:
            return ""

    def launch_args(self) -> list[str] | None:
        """Command line of the running Steam client (None if not found)."""
        pidfile = Path("~/.steam/steam.pid").expanduser()
        try:
            pid = int(pidfile.read_text().strip())
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except Exception:
            return None
        return [a.decode(errors="replace") for a in raw.split(b"\0") if a]

    def pipewire_capture(self) -> bool | None:
        """True if Steam runs with -pipewire (desktop capture for Remote Play)."""
        args = self.launch_args()
        if args is None:
            return None
        return any(a in ("-pipewire", "-pipewire-dmabuf") for a in args)

    def is_running(self) -> bool:
        pidfile = Path("~/.steam/steam.pid").expanduser()
        try:
            pid = int(pidfile.read_text().strip())
            if Path(f"/proc/{pid}").exists():
                comm = Path(f"/proc/{pid}/comm").read_text().strip()
                if "steam" in comm.lower():
                    return True
        except Exception:
            pass
        try:
            r = subprocess.run(["pgrep", "-x", "steam|steamwebhelper"], capture_output=True)
            return r.returncode == 0
        except FileNotFoundError:
            return False

    def open_url(self, url: str) -> None:
        """Hand a steam:// URL to the running client."""
        candidates = []
        if shutil.which("steam"):
            candidates.append(["steam", url])
        if self.is_flatpak and shutil.which("flatpak"):
            candidates.append(["flatpak", "run", "com.valvesoftware.Steam", url])
        if shutil.which("xdg-open"):
            candidates.append(["xdg-open", url])
        for c in candidates:
            try:
                subprocess.Popen(c, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True, env=clean_env())
                return
            except OSError:
                continue
        raise RuntimeError(_("Konnte Steam nicht aufrufen (weder 'steam' noch 'xdg-open' gefunden)"))

    def run_app(self, appid: int) -> None:
        self.open_url(f"steam://rungameid/{appid}")

    @staticmethod
    def app_processes(appid: int, root: int = 0) -> list[int]:
        """PIDs of a game Steam started: its `reaper SteamLaunch AppId=N` (or the given
        root PID) and all descendants."""
        children: dict[int, list[int]] = {}
        roots: list[int] = [root] if root else []
        for d in os.listdir("/proc"):
            if not d.isdigit():
                continue
            pid = int(d)
            try:
                with open(f"/proc/{d}/stat", "rb") as fh:
                    st = fh.read().decode(errors="replace")
                ppid = int(st.rsplit(")", 1)[1].split()[1])
                with open(f"/proc/{d}/cmdline", "rb") as fh:
                    args = fh.read().split(b"\0")
            except (OSError, ValueError, IndexError):
                continue
            children.setdefault(ppid, []).append(pid)
            if not root and args and args[0].endswith(b"reaper") and b"SteamLaunch" in args \
                    and f"AppId={appid}".encode() in args:
                roots.append(pid)
        out, todo = [], list(roots)
        while todo:
            p = todo.pop()
            out.append(p)
            todo += children.get(p, [])
        return out

    def stop_tree(self, pid: int, timeout: float = 6.0) -> int:
        """End a process and all its descendants (SIGTERM, then SIGKILL)."""
        return self._stop(self.app_processes(0, root=pid), timeout)

    def stop_app(self, appid: int, timeout: float = 6.0) -> int:
        """End a game Steam started (SIGTERM, then SIGKILL). Returns the number of processes."""
        return self._stop(self.app_processes(appid), timeout)

    @staticmethod
    def _stop(pids: list[int], timeout: float) -> int:
        import signal
        import time as _t
        for p in reversed(pids):
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                pass
        end = _t.time() + timeout
        while _t.time() < end and any(os.path.exists(f"/proc/{p}") for p in pids):
            _t.sleep(0.2)
        for p in pids:
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
        return len(pids)

    # ---------------------------------------------------------------- libsteam_api
    def find_libsteam_api(self) -> list[Path]:
        """64-bit libsteam_api.so builds shipped with installed games, best first."""
        hits: list[tuple[tuple, Path]] = []
        for lib in self.libraries():
            for p in glob.glob(str(lib / "common" / "*" / "**" / "libsteam_api.so"), recursive=True):
                path = Path(p)
                score = libsteam_api_score(path)
                if score:
                    hits.append((score, path))
        hits.sort(key=lambda t: t[0], reverse=True)
        return [p for _k, p in hits]


def libsteam_api_score(path: Path) -> tuple | None:
    """Rank a libsteam_api.so: 64-bit x86_64 and has the Remote Play invite API."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(20)
            if head[:4] != b"\x7fELF" or head[4] != 2 or int.from_bytes(head[18:20], "little") != 62:
                return None
            fh.seek(0)
            data = fh.read()
    except OSError:
        return None
    if b"SteamAPI_ISteamRemotePlay_BSendRemotePlayTogetherInvite" not in data:
        return None
    import re as _re
    versions = [int(v) for v in _re.findall(rb"SteamAPI_SteamRemotePlay_v(\d{3})", data)]
    rp_version = max(versions) if versions else 0
    has_ui = b"SteamAPI_ISteamRemotePlay_ShowRemotePlayTogetherUI" in data
    has_start = b"SteamAPI_ISteamRemotePlay_BStartRemotePlayTogether" in data
    has_register = b"SteamAPI_RegisterCallback" in data
    bundled = b"node_modules" not in str(path).encode()   # prefer libs shipped by games
    return (rp_version, has_ui or has_start, has_register, bundled, path.stat().st_mtime)


def clean_env() -> dict:
    """Environment for spawning host tools (no Steam runtime / overlay leftovers)."""
    env = dict(os.environ)
    for k in ("LD_PRELOAD", "PYTHONHOME", "PYTHONPATH"):
        env.pop(k, None)
    if "SYSTEM_LD_LIBRARY_PATH" in env:
        env["LD_LIBRARY_PATH"] = env["SYSTEM_LD_LIBRARY_PATH"]
    return env


def _intkey(k: str) -> int:
    try:
        return int(k)
    except ValueError:
        return 1 << 30


def _proton_sort_key(t: ProtonTool):
    n = t.name.lower()
    if "experimental" in n:
        return (2, 0.0)
    if "hotfix" in n:
        return (-1, 0.0)
    nums = re.findall(r"\d+(?:\.\d+)?", n)
    v = float(nums[0]) if nums else 0.0
    return (1 if n.startswith("proton") else 0, v)


def pick_launch(app: SteamApp) -> dict | None:
    """Choose the default launch entry: prefer Linux, fall back to Windows."""
    def os_of(e):
        return str(ipath(e, "config", "oslist", default="") or "").lower()

    def ok(e):
        if not iget(e, "executable"):
            return False
        if ipath(e, "config", "betakey"):
            return False
        t = str(iget(e, "type", "default")).lower()
        return t in ("default", "none", "")

    entries = [e for e in app.launch if ok(e)] or [e for e in app.launch if iget(e, "executable")]
    for want in ("linux", "", "windows"):
        for e in entries:
            o = os_of(e)
            if (want == "" and o == "") or (want and want in o):
                arch = str(ipath(e, "config", "osarch", default="") or "")
                if arch == "32" and any(str(ipath(x, "config", "osarch", default="")) == "64"
                                        and (want in os_of(x) if want else not os_of(x))
                                        for x in entries):
                    continue
                return {**e, "_os": "windows" if want == "windows" else "linux" if want else "any"}
    return None


# --------------------------------------------------------------------------- #
#  executable discovery
# --------------------------------------------------------------------------- #
def resolve_ci(base, rel: str) -> str | None:
    """Resolve *rel* below *base* ignoring case (Steam's Windows paths often differ in case)."""
    rel = str(rel).replace("\\", "/").strip()
    if rel.startswith("./"):
        rel = rel[2:]
    cur = Path(base)
    if os.path.isabs(rel):
        cur, rel = Path("/"), rel.lstrip("/")
    for part in [p for p in rel.split("/") if p and p != "."]:
        nxt = cur / part
        if not nxt.exists():
            try:
                hit = next((c for c in cur.iterdir() if c.name.lower() == part.lower()), None)
            except OSError:
                hit = None
            if hit is None:
                return None
            nxt = hit
        cur = nxt
    return str(cur)


_SKIP_EXE = re.compile(
    r"(unins|uninst|setup|install|redist|vc_?redist|vcredist|dxsetup|directx|dotnet|ue4prereq|"
    r"prereq|crash|report|easyanticheat|eac_|battleye|_be\.exe$|helper|updater|touchup|"
    r"cefprocess|subprocess|unitycrash|7z|python|java|notification|overlay|ffmpeg|ffprobe|"
    r"server|dedicated|autorun|benchmark|config|settings|editor|sdk|tool)", re.I)


def has_steam_drm(exe) -> bool:
    """True if a Windows .exe is wrapped with Steam's DRM (SteamStub, PE section ".bind").
    Such games refuse to start unless Steam launched exactly that app
    ("Application load error V:0000065432")."""
    import struct
    try:
        with open(exe, "rb") as f:
            head = f.read(0x40)
            if len(head) < 0x40 or head[:2] != b"MZ":
                return False
            pe = struct.unpack_from("<I", head, 0x3C)[0]
            f.seek(pe)
            hdr = f.read(24)
            if len(hdr) < 24 or hdr[:4] != b"PE\0\0":
                return False
            nsec, = struct.unpack_from("<H", hdr, 6)
            optsize, = struct.unpack_from("<H", hdr, 20)
            f.seek(pe + 24 + optsize)
            table = f.read(40 * min(nsec, 96))
    except OSError:
        return False
    return any(table[i:i + 8].rstrip(b"\0") == b".bind" for i in range(0, len(table) - 39, 40))


def _is_elf_exec(p: Path) -> bool:
    try:
        if not os.access(p, os.X_OK) or not p.is_file():
            return False
        with open(p, "rb") as fh:
            return fh.read(4) == b"\x7fELF"
    except OSError:
        return False


def scan_executables(folder: Path, name: str = "") -> list[Path]:
    """Guess the game's executable(s) in *folder*, best first."""
    if not folder.is_dir():
        return []
    want = re.sub(r"[^a-z0-9]", "", name.lower())
    cands: list[tuple[float, Path]] = []
    base_depth = len(folder.parts)
    elf_checks = 0
    seen_files = 0
    for root, dirs, files in os.walk(folder):
        depth = len(Path(root).parts) - base_depth
        seen_files += len(files)
        if seen_files > 20000:      # huge folders: stop, use what we have
            break
        if depth > 4:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in
                   ("_commonredist", "redist", "directx", "support", "__installer", "dotnet",
                    "vcredist", "easyanticheat", "battleye", "logs", "crashreporter",
                    "streamingassets", "node_modules", "plugins", "mods", "saves", "save",
                    "data", "content", "assets", "resources", "locale", "localization",
                    "shaders", "music", "sound", "sounds", "audio", "movies", "video", "docs",
                    "engine", "third_party", "thirdparty", "redistributables")
                   and not d.lower().endswith(("_data", ".app"))]
        for f in files:
            p = Path(root) / f
            low = f.lower()
            is_win = low.endswith(".exe")
            is_lin = low.endswith((".sh", ".x86_64", ".x86", ".appimage")) and os.access(p, os.X_OK)
            if not is_lin and not is_win and "." not in f and depth <= 2 and elf_checks < 60:
                elf_checks += 1     # opening files is slow on big/NTFS drives – keep it bounded
                is_lin = _is_elf_exec(p)
            if not (is_win or is_lin) or _SKIP_EXE.search(low):
                continue
            stem = re.sub(r"[^a-z0-9]", "", Path(low).stem.split(".")[0])
            score = 0.0
            if want and stem and (stem in want or want in stem):
                score += 50
            if "shipping" in low or low.endswith(".x86_64"):
                score += 15
            if "launcher" in low:
                score -= 10
            if is_lin:
                score += 8
            try:
                score += min(p.stat().st_size / 5_000_000, 20)
            except OSError:
                pass
            score -= depth * 4
            cands.append((score, p))
    cands.sort(key=lambda t: t[0], reverse=True)
    return [p for _k, p in cands]


def find_game_executable(app: "SteamApp") -> tuple[str, list[str], str | None] | None:
    """(exe, args, workdir) for a Steam game – from Steam's launch config, else by scanning."""
    import shlex
    entry = pick_launch(app)
    if entry:
        exe = resolve_ci(app.path, str(iget(entry, "executable")))
        if exe and os.path.isfile(exe):
            raw = str(iget(entry, "arguments") or "")
            try:
                args = shlex.split(raw)
            except ValueError:
                args = raw.split()
            wd = iget(entry, "workingdir")
            wd = resolve_ci(app.path, str(wd)) if wd else None
            log.info(_('Startdatei für %s aus Steam-Daten: %s'), app.name, exe)
            return exe, args, wd
        log.warning(_('Startdatei aus Steam-Daten für %s existiert nicht: %s'), app.name,
                    iget(entry, "executable"))
    else:
        log.warning(_('Keine Startkonfiguration für %s (%s) in appinfo.vdf'), app.name, app.appid)
    hits = scan_executables(app.path, app.name)
    if hits:
        log.info(_('Startdatei für %s per Suche geraten: %s'), app.name, hits[0])
        return str(hits[0]), [], None
    return None


# --------------------------------------------------------------------------- #
#  repair for localconfig.vdf damaged by RPT Anywhere <= 0.3.1
# --------------------------------------------------------------------------- #
def localconfig_damaged(path: Path) -> bool:
    """Old versions rewrote the file and turned \\n / \\t escapes into raw control chars."""
    try:
        text = path.read_text("utf-8", "surrogateescape")
    except OSError:
        return False
    return any(k == "s" and ("\n" in v or "\t" in v) for k, v, _a, _b in vdf._raw_tokens(text))


def repair_localconfigs(root: Path) -> list[tuple[bool, str]]:
    """Restore the oldest RPT backup (= state before RPT Anywhere first touched the file)."""
    msgs = []
    for lc in sorted(Path(root).glob("userdata/*/config/localconfig.vdf")):
        backups = sorted(lc.parent.glob("localconfig.vdf.rpta-backup-*"),
                         key=lambda p: int(p.name.rsplit("-", 1)[1]) if p.name.rsplit("-", 1)[1].isdigit() else 0)
        damaged = localconfig_damaged(lc)
        if not backups:
            msgs.append((False, _('{lc}: keine RPT-Sicherung vorhanden').format(lc=lc)
                        + (_(' – Datei sieht BESCHÄDIGT aus!') if damaged else _(' – nie verändert, ok.'))))
            continue
        orig = backups[0]
        broken = lc.with_name(f"localconfig.vdf.rpta-defekt-{int(time.time())}")
        shutil.copy2(lc, broken)
        shutil.copy2(orig, lc)
        msgs.append((True, _('{lc}: Original von {v1} wiederhergestellt (vorher {v2}; aktuelle Fassung gesichert als {name})').format(lc=lc, v1=time.ctime(orig.stat().st_mtime), v2=_('beschädigt') if damaged else _('unauffällig'), name=broken.name)))
    return msgs
