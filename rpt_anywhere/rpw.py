"""Client for RPT Anywhere's own Steam IPC helper (rpt_anywhere/steamipc.py).

The helper runs as a separate process (``--serve``) and talks to the running Steam
client directly through ``steamclient.so``; this class starts it, sends plain-word
commands and turns its JSON lines into Qt signals. The protocol follows Remote Play
Whatever's ``--serve`` protocol (v1), whose engine the helper is a port of.
"""
from __future__ import annotations

import base64
import json
import logging
import sys
import time
from collections import deque
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from .i18n import _

log = logging.getLogger("rpt")

APPDIR = Path(__file__).resolve().parents[1]


class RPW(QObject):
    """Runs the Steam IPC helper and keeps the latest state. ``status`` is the
    helper's status object (game, screen, session, link, guests, waiting)."""
    ready = Signal(dict)
    status = Signal(dict)
    friends = Signal(list)
    invite = Signal(dict)
    joined = Signal(dict)
    left = Signal(dict)
    notice = Signal(str)
    error = Signal(dict)
    playing = Signal(dict)
    stopped = Signal(str)
    owned = Signal(list)

    RETRY_S = 10
    FRIENDS_EVERY = 15          # status polls (2 s) between two reads of the friends list

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc: QProcess | None = None
        self.is_ready = False
        self.me = ""
        self.info: dict = {}
        self.state: dict = {}
        self.history: deque[str] = deque(maxlen=300)     # IPC log shown under "Setup"
        self._buf = b""
        self._err = b""
        self._want = False
        self._last_error = ""
        self._poll = QTimer(self, interval=2000, timeout=self._poll_steam)
        self._polls = 0
        self._retry = QTimer(self, singleShot=True, timeout=self._start)

    # ------------------------------------------------------------ lifecycle
    def start(self, _path=None):
        self._want = True
        if not self.running:
            self._start()

    @property
    def running(self) -> bool:
        return bool(self.proc and self.proc.state() != QProcess.NotRunning)

    @property
    def last_error(self) -> str:
        return self._last_error

    def _start(self):
        if not self._want or self.running:
            return
        self.is_ready = False
        self._buf = self._err = b""
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        for k in ("PYTHONPATH", "PYTHONHOME", "LD_PRELOAD"):
            env.remove(k)
        p.setProcessEnvironment(env)
        p.setProgram(sys.executable)
        p.setArguments(["-I", "-c",
                        "import sys; sys.path.insert(0, sys.argv[1]); "
                        "from rpt_anywhere.steamipc import main; sys.exit(main(['--serve']))",
                        str(APPDIR)])
        p.readyReadStandardOutput.connect(self._read)
        p.readyReadStandardError.connect(self._read_err)
        p.finished.connect(self._finished)
        self.proc = p
        log.info(_('Verbinde direkt mit Steam (Steam IPC) …'))
        p.start()

    def stop(self, end_session: bool = False):
        """Stop the helper. end_session=False keeps a running Remote Play session in Steam."""
        self._want = False
        self._retry.stop()
        self._poll.stop()
        if not self.running:
            return
        if end_session:
            self.send("end")
        self.send("quit")
        if not self.proc.waitForFinished(3000):
            self.proc.kill()
            self.proc.waitForFinished(1000)

    def restart(self):
        self.stop()
        self._last_error = ""
        self.start()

    def _poll_steam(self):
        self.send("status")
        self._polls += 1
        if self._polls % self.FRIENDS_EVERY == 0:
            self.request_friends()

    def request_owned(self, appids: list[int]):
        import base64
        self.send("owned " + base64.b64encode(json.dumps([int(a) for a in appids]).encode()).decode())

    def send(self, cmd: str):
        if cmd not in ("status", "friends"):
            self._note("→ " + cmd[:200])
        if self.running and (self.is_ready or cmd == "quit"):
            self.proc.write((cmd + "\n").encode())

    # ------------------------------------------------------------ commands
    def request_link(self):
        self.send("link")

    def invite_friend(self, steamid: int):
        self.send(f"invite {int(steamid)}")

    def end_session(self):
        self.send("end")

    def remove_guest(self, key: str):
        self.send(f"remove {key}")

    def set_input(self, key: str, keyboard: bool, mouse: bool, controller: bool):
        self.send(f"input {key} {int(keyboard)} {int(mouse)} {int(controller)}")

    def request_friends(self):
        self.send("friends")

    def play(self, name: str, exe: str, start_dir: str, args: str, kind: str = "play"):
        spec = {"name": name, "exe": exe, "dir": start_dir, "args": args, "kind": kind}
        self.send("play " + base64.b64encode(json.dumps(spec).encode()).decode())

    def remove_shortcut(self, appid: int):
        self.send(f"rmshortcut {int(appid)}")

    # ------------------------------------------------------------ state helpers
    @property
    def game(self) -> dict | None:
        return self.state.get("game") or None

    @property
    def game_appid(self) -> int:
        g = self.game
        try:
            return int(g["id"]) & 0xFFFFFF if g and g.get("steam") else 0
        except (KeyError, ValueError):
            return 0

    # ------------------------------------------------------------ io
    def _read(self):
        self._buf += bytes(self.proc.readAllStandardOutput())
        while b"\n" in self._buf:
            line, self._buf = self._buf.split(b"\n", 1)
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                log.debug("Steam IPC: %s", line[:300])
                continue
            self._handle(msg)

    def _read_err(self):
        data = bytes(self.proc.readAllStandardError())
        self._err = (self._err + data)[-8000:]
        for line in data.decode(errors="replace").splitlines():
            if line.strip():
                log.info("%s", line.strip()[:400])
                self._note("! " + line.strip()[:300])

    def _note(self, text: str):
        self.history.append(time.strftime("%H:%M:%S ") + text)

    def _handle(self, m: dict):
        ev = m.get("event")
        if ev not in ("status", "friends"):
            self._note("← " + json.dumps(m, ensure_ascii=False)[:300])
        if ev == "ready":
            self.is_ready = True
            self.me = m.get("name", "")
            self.info = m
            self._last_error = ""
            log.info(_('Steam IPC bereit, angemeldet als %s (temporäre Verknüpfungen: %s)'),
                     self.me, _("ja") if m.get("temporary") else _("nein"))
            self.ready.emit(m)
            self.send("status")
            self.send("friends")
            self._poll.start()
        elif ev == "status":
            self.state = m
            self.status.emit(m)
        elif ev == "friends":
            self.friends.emit(m.get("friends", []))
        elif ev == "invite":
            if m.get("result") == "ok":
                log.info(_('Einladung ok (%s) %s'), m.get("steamid"), m.get("url", ""))
            else:
                log.warning(_('Einladung fehlgeschlagen (%s): %s'), m.get("code"), m.get("message"))
            self.invite.emit(m)
            self.send("status")
        elif ev == "joined":
            log.info(_('%s ist beigetreten'), m.get("name") or m.get("steamid"))
            self.joined.emit(m)
            self.send("status")
        elif ev == "left":
            log.info(_('%s hat die Session verlassen'), m.get("name") or m.get("steamid"))
            self.left.emit(m)
            self.send("status")
        elif ev == "owned":
            self.owned.emit(m.get("apps") or [])
        elif ev == "playing":
            self.playing.emit(m)
        elif ev in ("notice", "group-failed"):
            log.info("Steam IPC: %s", m.get("message"))
            self.notice.emit(m.get("message", ""))
        elif ev == "ended":
            self.send("status")
        elif ev == "error":
            self._last_error = m.get("message") or m.get("error", "")
            log.warning(_('Steam-IPC-Fehler: %s'), self._last_error)
            self.error.emit(m)

    def _finished(self, code, _status):
        self._poll.stop()
        was_ready = self.is_ready
        self.is_ready = False
        err = self._err.decode(errors="replace").strip()
        if err and not was_ready and not self._last_error:
            self._last_error = err.splitlines()[-1][:300]
        if code not in (0, 1) and was_ready:
            self._last_error = _('Steam IPC unerwartet beendet (Code {code}).').format(code=code)
        log.info(_('Steam IPC beendet (Code %s)'), code)
        self.state = {}
        self.stopped.emit(self._last_error)
        if self._want:
            self._retry.start(self.RETRY_S * 1000)
