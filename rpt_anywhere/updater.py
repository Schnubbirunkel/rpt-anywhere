"""Built-in updater: checks GitHub for a newer release, downloads the archive, verifies
its SHA-256 checksum and runs the release's install.sh.

Only used when RPT Anywhere runs from its own installation
(``~/.local/share/rpt-anywhere/app``); a git checkout or a distribution package is
left alone.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from . import __version__
from .i18n import _
from .log import log

REPO = "Schnubbirunkel/rpt-anywhere"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases"
APPDIR = Path(__file__).resolve().parents[1]
INSTALL_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "rpt-anywhere" / "app"


def parse_version(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4]) or (0,)


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def can_self_update() -> bool:
    """True if this copy was installed by install.sh (and may be replaced)."""
    try:
        return APPDIR.resolve() == INSTALL_DIR.resolve() and os.access(APPDIR, os.W_OK)
    except OSError:
        return False


def _get(url: str, timeout: float = 20.0) -> bytes:
    req = urllib.request.Request(url, headers={
        "User-Agent": f"rpt-anywhere/{__version__}",
        "Accept": "application/vnd.github+json" if "api.github.com" in url else "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def latest_release() -> dict:
    """{"version", "tag", "url", "notes", "archive", "sha256"} of the newest release."""
    data = json.loads(_get(API))
    tag = data.get("tag_name", "")
    out = {"tag": tag, "version": tag.lstrip("v"), "url": data.get("html_url") or RELEASES,
           "notes": data.get("body") or "", "archive": "", "sha256": ""}
    for a in data.get("assets", []):
        name = a.get("name", "")
        if name.endswith(".tar.gz"):
            out["archive"] = a.get("browser_download_url", "")
        elif name.endswith(".tar.gz.sha256"):
            out["sha256"] = a.get("browser_download_url", "")
    return out


def install(rel: dict, progress=lambda done, total: None) -> None:
    """Download, verify and install a release (blocking)."""
    if not rel.get("archive") or not rel.get("sha256"):
        raise RuntimeError(_('Das Release enthält kein Archiv mit Prüfsumme.'))
    want = _get(rel["sha256"]).decode().split()[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", want):
        raise RuntimeError(_('Ungültige Prüfsumme im Release.'))
    tmp = Path(tempfile.mkdtemp(prefix="rpta-update-"))
    try:
        arc = tmp / "release.tar.gz"
        req = urllib.request.Request(rel["archive"], headers={"User-Agent": f"rpt-anywhere/{__version__}"})
        h = hashlib.sha256()
        with urllib.request.urlopen(req, timeout=30) as r, open(arc, "wb") as fh:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while chunk := r.read(65536):
                fh.write(chunk)
                h.update(chunk)
                done += len(chunk)
                progress(done, total)
        if h.hexdigest() != want:
            raise RuntimeError(_('Prüfsumme stimmt nicht – Download beschädigt, nichts wurde geändert.'))
        out = tmp / "x"
        out.mkdir()
        with tarfile.open(arc) as tf:
            for m in tf.getmembers():
                p = Path(m.name)
                if p.is_absolute() or ".." in p.parts or m.issym() or m.islnk() or m.isdev():
                    raise RuntimeError(_('Unerwarteter Inhalt im Archiv: {name}').format(name=m.name))
            tf.extractall(out)
        roots = [d for d in out.iterdir() if d.is_dir()]
        if len(roots) != 1 or not (roots[0] / "install.sh").is_file():
            raise RuntimeError(_('install.sh fehlt im Archiv.'))
        env = {k: v for k, v in os.environ.items()
               if k not in ("LD_PRELOAD", "PYTHONPATH", "PYTHONHOME")}
        r = subprocess.run(["bash", str(roots[0] / "install.sh")], cwd=roots[0], env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=900)
        for line in r.stdout.splitlines():
            log.info("install.sh: %s", line)
        if r.returncode != 0:
            raise RuntimeError(_('install.sh ist fehlgeschlagen (Code {code}) – Details im Log.').format(code=r.returncode))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class CheckThread(QThread):
    found = Signal(dict)          # newer release
    current = Signal(str)         # up to date (latest version)
    failed = Signal(str)

    def run(self):
        try:
            rel = latest_release()
        except Exception as e:                # network, rate limit, no release yet …
            self.failed.emit(str(e))
            return
        if rel["version"] and is_newer(rel["version"]):
            self.found.emit(rel)
        else:
            self.current.emit(rel["version"])


class InstallThread(QThread):
    progress = Signal(int, int)
    done = Signal()
    failed = Signal(str)

    def __init__(self, rel: dict, parent=None):
        super().__init__(parent)
        self.rel = rel

    def run(self):
        try:
            install(self.rel, lambda d, t: self.progress.emit(d, t))
        except Exception as e:
            self.failed.emit(str(e))
            return
        self.done.emit()
