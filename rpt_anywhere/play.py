"""Started by Steam through a temporary non-Steam shortcut (``rpt-anywhere --play TOKEN``).

The app wrote the game to start into ``~/.cache/rpt-anywhere/play/TOKEN.json``. This
replaces itself with the game (``exec``), so the game *is* the process Steam started:
Steam tracks it, injects its overlay and streams it. Standard library only – it runs
under the system's python3, without the app's virtual environment.
"""
from __future__ import annotations

import json
from dataclasses import asdict
import os
import sys
import time

from .config import CACHE_DIR, Config, Game
from .launcher import LaunchError, plan
from .steam_lib import Steam

PLAY_DIR = CACHE_DIR / "play"


def request_path(token: str):
    return PLAY_DIR / f"{token}.json"


def pid_path(token: str):
    return PLAY_DIR / f"{token}.pid"


def write_request(game: Game, logfile: str) -> str:
    """Called by the app: store what Steam's shortcut should start; returns the token."""
    import uuid
    PLAY_DIR.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:12]
    request_path(token).write_text(json.dumps({"game": asdict(game), "log": logfile,
                                               "created": time.time()}))
    for old in PLAY_DIR.glob("*"):          # tidy up old requests
        try:
            if time.time() - old.stat().st_mtime > 7 * 86400:
                old.unlink()
        except OSError:
            pass
    return token


# Steam's Remote Play captures a game's window through X11/XWayland (with the overlay
# hooked into the game). A native Wayland window can't be captured – the guest sees
# nothing or a frozen picture. So games started this way are pushed onto XWayland.
X11_HINTS = {"SDL_VIDEODRIVER": "x11", "GDK_BACKEND": "x11", "QT_QPA_PLATFORM": "xcb",
             "ELECTRON_OZONE_PLATFORM_HINT": "x11", "OZONE_PLATFORM": "x11",
             "CLUTTER_BACKEND": "x11", "MOZ_ENABLE_WAYLAND": "0"}


def force_x11(env: dict, game_env: dict) -> list[str]:
    """Ask toolkits to use XWayland unless the game's own environment says otherwise.
    Returns what was changed (for the log)."""
    if not env.get("WAYLAND_DISPLAY") or not env.get("DISPLAY") or "WAYLAND_DISPLAY" in game_env:
        return []
    changed = []
    for k, v in X11_HINTS.items():
        if k not in game_env:
            env[k] = v
            changed.append(f"{k}={v}")
    # Unset PROTON_ENABLE_WAYLAND rather than setting "0" (some Proton forks treat any non-empty value as truthy)
    if "PROTON_ENABLE_WAYLAND" not in game_env and "PROTON_ENABLE_WAYLAND" in env:
        env.pop("PROTON_ENABLE_WAYLAND", None)
        changed.append("PROTON_ENABLE_WAYLAND=(unset)")
    # WAYLAND_DISPLAY stays: programs that insist on Wayland (e.g. Electron apps started with
    # --ozone-platform=wayland) would exit at once without it. For those add
    # --ozone-platform=x11 to the game's arguments.
    return changed


def main(token: str) -> int:
    try:
        req = json.loads(request_path(token).read_text())
    except (OSError, ValueError) as e:
        print(f"RPT Anywhere: no start request {token}: {e}", file=sys.stderr)
        return 1
    game = Game.from_dict(req["game"])
    cfg = Config.load()
    steam = Steam(cfg.steam_root or None)
    steam_env = {"LD_PRELOAD": os.environ.get("RPTA_GAME_LD_PRELOAD", "")}
    if os.environ.get("RPTA_GAME_LD_LIBRARY_PATH"):
        steam_env["LD_LIBRARY_PATH"] = os.environ["RPTA_GAME_LD_LIBRARY_PATH"]
    logfile = req.get("log") or ""
    try:
        p = plan(game, steam, cfg.default_proton, donor=steam_env, container=False,
                 use_runtime=cfg.proton_runtime)
    except LaunchError as e:
        if logfile:
            with open(logfile, "a") as fh:
                fh.write(f"\n!! {e}\n")
        print(f"RPT Anywhere: {e}", file=sys.stderr)
        return 1
    env = dict(p.env)
    for k in ("RPTA_GAME_LD_PRELOAD", "RPTA_GAME_LD_LIBRARY_PATH"):
        env.pop(k, None)
    x11 = force_x11(env, game.env or {})
    pid_path(token).write_text(str(os.getpid()))
    if logfile:
        try:
            fd = os.open(logfile, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
            if x11:
                os.write(fd, f"# window: XWayland ({', '.join(x11)})\n".encode())
            os.write(fd, f"# started by Steam (temporary shortcut), pid {os.getpid()}\n"
                         f"# {' '.join(p.argv)}\n# cwd={p.cwd}\n\n".encode())
            os.dup2(fd, 1)
            os.dup2(fd, 2)
            os.close(fd)
        except OSError:
            pass
    try:
        os.chdir(p.cwd or os.path.dirname(p.argv[0]) or os.getcwd())
    except OSError:
        pass
    os.execvpe(p.argv[0], p.argv, env)
    return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
