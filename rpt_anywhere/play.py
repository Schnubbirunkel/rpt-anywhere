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
        p = plan(game, steam, cfg.default_proton, donor=steam_env, container=False)
    except LaunchError as e:
        if logfile:
            with open(logfile, "a") as fh:
                fh.write(f"\n!! {e}\n")
        print(f"RPT Anywhere: {e}", file=sys.stderr)
        return 1
    env = dict(p.env)
    for k in ("RPTA_GAME_LD_PRELOAD", "RPTA_GAME_LD_LIBRARY_PATH"):
        env.pop(k, None)
    pid_path(token).write_text(str(os.getpid()))
    if logfile:
        try:
            fd = os.open(logfile, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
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
