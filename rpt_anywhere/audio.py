"""Which sound output Steam sends to Remote Play guests.

While streaming, Steam records the host's sound with a PulseAudio/PipeWire recording
stream. Depending on the audio setup (several sound cards, virtual sinks, Discord
routing, an old WirePlumber state) it can end up on the wrong device and guests hear
nothing. With a chosen output, RPT Anywhere moves Steam's recording to the monitor of
that output (`pactl move-source-output`). Needs `pactl` (pipewire-pulse or PulseAudio).
"""
from __future__ import annotations

import json
import shutil
import subprocess

from .log import log

STEAM_BINARIES = ("steam", "steamwebhelper", "steam-runtime-launcher-service")


def _pactl(*args: str, timeout: float = 4.0) -> str | None:
    """Output of pactl, None if it isn't there or failed."""
    exe = shutil.which("pactl")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True,
                           errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def available() -> bool:
    return bool(shutil.which("pactl"))


def _json(kind: str) -> list[dict]:
    out = _pactl("-f", "json", "list", kind) or ""
    try:
        data = json.loads(out) if out.strip() else []
        return data if isinstance(data, list) else []
    except ValueError:
        return []


def sinks() -> list[tuple[str, str]]:
    """(name, description) of all sound outputs."""
    res = []
    for s in _json("sinks"):
        name = s.get("name") or ""
        if name:
            desc = s.get("description")
            # pactl's JSON output writes "(null)" for descriptions with umlauts etc.
            res.append((name, desc if desc and desc != "(null)" else name))
    if not res:                       # older pactl without JSON
        for line in (_pactl("list", "short", "sinks") or "").splitlines():
            parts = line.split("\t")
            if len(parts) > 1:
                res.append((parts[1], parts[1]))
    return res


def default_sink() -> str:
    return (_pactl("get-default-sink") or "").strip()


def steam_recordings() -> list[dict]:
    """Recording streams of Steam (its Remote Play / streaming audio capture). Steam's
    voice chat microphone is left alone."""
    out = []
    for so in _json("source-outputs"):
        props = so.get("properties") or {}
        binary = str(props.get("application.process.binary", "")).lower()
        app = str(props.get("application.name", "")).lower()
        media = str(props.get("media.name", "")).lower()
        if binary not in STEAM_BINARIES and "steam" not in app:
            continue
        if "voice" in media or "voice" in app or "mic" in media:
            continue
        out.append({"index": so.get("index"), "source": so.get("source"),
                    "app": props.get("application.name", ""), "media": props.get("media.name", "")})
    return out


def source_index(name: str) -> int | None:
    for s in _json("sources"):
        if s.get("name") == name:
            return s.get("index")
    return None


def route_steam_to(sink: str) -> int:
    """Move Steam's recording streams to the monitor of *sink*. Returns how many were moved."""
    if not sink:
        return 0
    monitor = sink + ".monitor"
    mon_idx = source_index(monitor)
    moved = 0
    for rec in steam_recordings():
        if rec["index"] is None or (mon_idx is not None and rec["source"] == mon_idx):
            continue
        if _pactl("move-source-output", str(rec["index"]), monitor) is not None:
            moved += 1
            log.info("Audio: Steam-Aufnahme %s (%s / %s) → %s", rec["index"], rec["app"], rec["media"], monitor)
    return moved
