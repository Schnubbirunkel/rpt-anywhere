"""Direct Remote Play Together control through the running Steam client.

A Python port of the Steam-side engine of Remote Play Whatever
(https://github.com/Casual-Gamer8001/RemotePlayWhatever, MIT; originally
m4dEngi/RemotePlayWhatever): it loads Steam's own ``steamclient.so``, connects to
the running client over its local pipe, fetches the internal
``IClientRemoteClientManager`` (and ``IClientShortcuts``) from ``IClientEngine``
and resolves their methods **by name**, because Valve inserts and reorders them
between Steam builds. Each method stub loads its own name as a string near its
start (``lea reg,[rip+disp32]``); scanning for that gives a name -> vtable slot
map at runtime.

With that it creates Remote Play Together groups, invites and guest links for
**whatever game Steam is running, under that game's own AppID**, toggles guests'
keyboard/mouse/controller and ends sessions. Games outside Steam run as
*temporary* non-Steam shortcuts (Steam forgets them on restart).

It runs as its own process (``python3 -m rpt_anywhere.steamipc --serve``) – a
wrong call into Steam's internals can only take this helper down, not the app –
and speaks RPW's ``--serve`` protocol (JSON lines on stdout, plain-word commands
on stdin) plus ``play`` and ``rmshortcut``.

Standard library only.
"""
from __future__ import annotations

import base64
import ctypes as C
import json
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import threading
import time

PROTOCOL = 1
BUILD = "rpta-ipc-1"

# ------------------------------------------------------------------ interface versions
STEAMCLIENT = b"SteamClient019"
CLIENTENGINE = b"CLIENTENGINE_INTERFACE_VERSION005"
STEAMUSER = b"SteamUser019"
STEAMFRIENDS = b"SteamFriends015"
STEAMAPPS = b"STEAMAPPS_INTERFACE_VERSION001"
STEAMAPPS8 = b"STEAMAPPS_INTERFACE_VERSION008"      # ISteamApps: slot 6 = BIsSubscribedApp
APPS8_IS_SUBSCRIBED_APP = 6
STEAMREMOTEPLAY = b"STEAMREMOTEPLAY_INTERFACE_VERSION001"

# ISteamClient019 slots (public, stable)
SC_CREATE_PIPE, SC_RELEASE_PIPE, SC_CONNECT_GLOBAL_USER = 0, 1, 2
SC_RELEASE_USER, SC_GET_USER, SC_GET_FRIENDS = 4, 5, 8
SC_GET_APPS, SC_SHUTDOWN_IF_ALL_CLOSED, SC_GET_REMOTEPLAY = 15, 23, 40
# ISteamUser019 / ISteamFriends015 / ISteamApps001 / ISteamRemotePlay001 slots
USER_GET_STEAMID = 2
FR_GET_FRIEND_COUNT, FR_GET_FRIEND_BY_INDEX = 3, 4
FR_GET_PERSONA_STATE, FR_GET_PERSONA_NAME, FR_GET_GAME_PLAYED = 6, 7, 8
FR_REPLY_TO_FRIEND = 65
APPS_GET_APP_DATA = 0
# ISteamRemotePlay001: GetSessionCount, GetSessionID, GetSessionSteamID, GetSessionClientName, …
RP_SESSION_COUNT, RP_SESSION_ID, RP_SESSION_STEAMID, RP_SESSION_NAME = 0, 1, 2, 3
# IClientEngine: unnamed methods, fixed slots (as in OpenSteamworks / RPW), called guarded
ENGINE_REMOTE_CLIENT_MANAGER, ENGINE_SHORTCUTS = 56, 58

FRIEND_FLAG_IMMEDIATE = 0x04
PERSONA_STATES = ["offline", "online", "busy", "away", "snooze", "trade", "play"]

# callbacks
CB_RP_SESSION_CONNECTED = 5701
CB_RP_SESSION_DISCONNECTED = 5702
CB_CLIENT_RCM = 1100000
CB_START_STREAM = CB_CLIENT_RCM + 11
CB_STOP_STREAM = CB_CLIENT_RCM + 12
CB_INVITE_RESULT = CB_CLIENT_RCM + 28

LAUNCH_RESULTS = {
    1: "OK", 2: "Fail", 3: "Requires UI", 4: "Requires launch option", 5: "Requires EULA",
    6: "Timeout", 7: "Stream timeout", 8: "Stream client failed", 9: "Other session playing",
    10: "Downloading", 11: "Downloading failed", 12: "Stream server not configured",
    13: "Unsupported", 14: "Busy", 15: "Not allowed", 16: "Already streaming",
    23: "Busy", 26: "Canceled", 27: "Invisible", 28: "Restricted country",
}

# a guest link's "player": SteamID with account 0 in the public universe
GUEST_LINK_STEAMID = (1 << 56) | (1 << 52) | (1 << 32)


_HOME = os.path.expanduser("~")


def log(*a):
    text = " ".join(str(x) for x in a)
    if _HOME and _HOME != "/":
        text = text.replace(_HOME + "/", "~/")
    print("[steamipc]", text, file=sys.stderr, flush=True)


def emit(**m):
    sys.stdout.write(json.dumps(m, ensure_ascii=False) + "\n")
    sys.stdout.flush()


# ======================================================================= memory
class Module:
    """The mapped, readable segments of a loaded shared object (from /proc/self/maps).
    Every read is confined to one segment: reading an unmapped gap would SIGSEGV."""

    def __init__(self, path: str):
        real = os.path.realpath(path)
        self.segs: list[tuple[int, int]] = []
        with open("/proc/self/maps") as fh:
            for line in fh:
                parts = line.split(None, 5)
                if len(parts) < 6 or os.path.realpath(parts[5].strip()) != real:
                    continue
                if "r" not in parts[1]:
                    continue
                lo, hi = (int(x, 16) for x in parts[0].split("-"))
                self.segs.append((lo, hi))
        self.segs.sort()

    def end_of(self, addr: int) -> int:
        for lo, hi in self.segs:
            if lo <= addr < hi:
                return hi
        return 0

    def readable(self, addr: int, n: int) -> bool:
        return any(lo <= addr and addr + n <= hi for lo, hi in self.segs)

    def read(self, addr: int, n: int) -> bytes:
        end = self.end_of(addr)
        if not end:
            return b""
        return C.string_at(addr, min(n, end - addr))

    def ptr(self, addr: int) -> int:
        if not self.readable(addr, 8):
            return 0
        return struct.unpack("<Q", C.string_at(addr, 8))[0]

    @staticmethod
    def obj_ptr(addr: int) -> int:
        """First pointer of an object anywhere in this process (heap, .bss, …) – the
        vtable pointer. Interface objects usually live outside the file mappings."""
        if not addr or addr % 8:
            return 0
        for _ in range(2):
            for lo, hi in _process_maps(refresh=_ > 0):
                if lo <= addr and addr + 8 <= hi:
                    return struct.unpack("<Q", C.string_at(addr, 8))[0]
        return 0


_MAPS: list[tuple[int, int]] = []


def _process_maps(refresh: bool = False) -> list[tuple[int, int]]:
    """Readable mappings of this process."""
    global _MAPS
    if refresh or not _MAPS:
        out = []
        with open("/proc/self/maps") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) >= 2 and parts[1].startswith("r"):
                    lo, hi = (int(x, 16) for x in parts[0].split("-"))
                    out.append((lo, hi))
        _MAPS = out
    return _MAPS


_LEA = re.compile(rb"(?=([\x48\x4C\x49\x4D])\x8D([\x05\x0D\x15\x1D\x25\x2D\x35\x3D]))")
_IDENT = re.compile(rb"^[A-Za-z_][A-Za-z0-9_]{5,}$")


def names_in(mod: Module, fn: int) -> list[tuple[str, int]]:
    """The identifier strings a method stub loads via `lea reg,[rip+disp32]`, in order."""
    code = mod.read(fn, 407)
    out: list[tuple[str, int]] = []
    for m in _LEA.finditer(code):
        k = m.start()
        if k >= 400 or k + 7 > len(code) or len(out) >= 8:
            break
        disp = struct.unpack_from("<i", code, k + 3)[0]
        target = fn + k + 7 + disp
        raw = mod.read(target, 96)
        if not raw:
            continue
        s = raw.split(b"\0", 1)[0]
        if not s or any(c < 32 or c > 126 for c in s):
            continue
        if _IDENT.match(s) and sum(c in b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz" for c in s) >= 4:
            out.append((s.decode(), k))
    return out


def scan_vtable(mod: Module, iface: int) -> dict[str, int]:
    """name -> vtable slot for an interface object living in `mod`."""
    vt = Module.obj_ptr(iface)
    if not vt or not mod.end_of(vt):
        return {}
    vt_end = mod.end_of(vt)
    per_slot: list[list[tuple[str, int]]] = []
    loading: dict[str, int] = {}
    for i in range(400):
        slot = vt + 8 * i
        if slot + 8 > vt_end:
            break
        fn = mod.ptr(slot)
        if not mod.end_of(fn):
            break
        names = names_in(mod, fn)
        per_slot.append(names)
        for n in {n for n, _ in names}:
            loading[n] = loading.get(n, 0) + 1
    common = max(2, len(per_slot) // 4)     # a name most stubs load is the interface's own
    result: dict[str, int] = {}
    loaded_at: dict[str, int] = {}
    for i, names in enumerate(per_slot):
        for n, at in names:
            if loading.get(n, 0) > common:
                continue
            if n not in loaded_at or at < loaded_at[n]:
                result[n] = i
                loaded_at[n] = at
            break
    return result


class Iface:
    """A C++ interface pointer: call vtable slots (``this`` is the first argument on x86-64)."""

    def __init__(self, ptr: int, mod: Module | None = None, names: dict | None = None):
        self.ptr = ptr or 0
        self.mod = mod
        self.names = names or {}

    def __bool__(self):
        return bool(self.ptr)

    def fn(self, slot: int, restype, *argtypes):
        vt = C.cast(C.c_void_p(self.ptr), C.POINTER(C.c_void_p))[0]
        addr = C.cast(C.c_void_p(vt), C.POINTER(C.c_void_p))[slot]
        return C.CFUNCTYPE(restype, C.c_void_p, *argtypes)(addr)

    def call(self, slot: int, restype, argtypes=(), *args):
        return self.fn(slot, restype, *argtypes)(self.ptr, *args)

    def has(self, name: str) -> bool:
        return name in self.names

    def named(self, name: str, restype, argtypes=(), *args, default=None):
        if name not in self.names:
            return default
        return self.call(self.names[name], restype, argtypes, *args)


def player_words(steamid: int, guest: int, group: int) -> list[int]:
    """RemotePlayPlayer_t (#pragma pack 1, 36 bytes: SteamID, guest, group, 2×u64, u32) as
    the five 8-byte stack words of a by-value MEMORY-class argument (x86-64 SysV)."""
    raw = struct.pack("<QIIQQI", steamid, guest, group, 0, 0, 0) + b"\0\0\0\0"
    return list(struct.unpack("<5Q", raw))


def parse_player(b: bytes, off: int = 0) -> dict:
    sid, guest, group = struct.unpack_from("<QII", b, off)
    return {"steamid": sid, "guest": guest, "group": group, "raw": b[off:off + 36]}


# ======================================================================= Steam
class SteamIPC:
    def __init__(self):
        self.lib = None
        self.mod: Module | None = None
        self.client = Iface(0)
        self.pipe = 0
        self.user = 0
        self.steam_user = Iface(0)
        self.friends = Iface(0)
        self.apps = Iface(0)
        self.apps8 = Iface(0)
        self.remoteplay = Iface(0)
        self.rcm = Iface(0)
        self.shortcuts = Iface(0)
        self.me = 0
        self.path = ""
        self._cb_msg = None

    # -------------------------------------------------------------- loading
    @staticmethod
    def candidates() -> list[str]:
        home = os.path.expanduser("~")
        out = []
        env = os.environ.get("RPTA_STEAMCLIENT")
        if env:
            out.append(env)
        out += [f"{home}/.steam/sdk64/steamclient.so",
                f"{home}/.local/share/Steam/linux64/steamclient.so",
                f"{home}/.steam/steam/linux64/steamclient.so",
                f"{home}/.steam/root/linux64/steamclient.so",
                f"{home}/.var/app/com.valvesoftware.Steam/.local/share/Steam/linux64/steamclient.so"]
        seen, res = set(), []
        for p in out:
            r = os.path.realpath(p)
            if os.path.isfile(r) and r not in seen:
                seen.add(r)
                res.append(p)
        return res

    def init(self) -> tuple[bool, str, str]:
        """(ok, error code, message). Error codes as in RPW's protocol."""
        libs = self.candidates()
        if not libs:
            return False, "steam-not-running", "steamclient.so not found – is Steam installed?"
        last = ""
        for path in libs:
            try:
                self.lib = C.CDLL(path)
                self.mod = Module(path)
                break
            except OSError as e:
                last = str(e)
        else:
            return False, "steam-not-running", f"steamclient.so could not be loaded: {last}"
        self.path = os.path.realpath(path)
        log("loaded", self.path, f"({len(self.mod.segs)} segments)")
        L = self.lib
        L.CreateInterface.restype = C.c_void_p
        L.CreateInterface.argtypes = [C.c_char_p, C.POINTER(C.c_int)]
        L.Steam_BGetCallback.restype = C.c_bool
        L.Steam_BGetCallback.argtypes = [C.c_int32, C.c_void_p]
        L.Steam_FreeLastCallback.restype = C.c_bool
        L.Steam_FreeLastCallback.argtypes = [C.c_int32]

        self.client = Iface(L.CreateInterface(STEAMCLIENT, None))
        if not self.client:
            return False, "steam-not-running", "Steam's client interface is missing."
        self.pipe = self.client.call(SC_CREATE_PIPE, C.c_int32)
        if not self.pipe:
            return False, "steam-not-running", "Steam is not running."
        self.user = self.client.call(SC_CONNECT_GLOBAL_USER, C.c_int32, (C.c_int32,), self.pipe)
        if not self.user:
            self.client.call(SC_RELEASE_PIPE, C.c_bool, (C.c_int32,), self.pipe)
            self.pipe = 0
            return False, "not-signed-in", "Steam is running, but nobody is signed in."
        get_u = (C.c_int32, C.c_int32, C.c_char_p)
        self.steam_user = Iface(self.client.call(SC_GET_USER, C.c_void_p, get_u, self.user, self.pipe, STEAMUSER))
        self.friends = Iface(self.client.call(SC_GET_FRIENDS, C.c_void_p, get_u, self.user, self.pipe, STEAMFRIENDS))
        self.apps = Iface(self.client.call(SC_GET_APPS, C.c_void_p, get_u, self.user, self.pipe, STEAMAPPS))
        self.apps8 = Iface(self.client.call(SC_GET_APPS, C.c_void_p, get_u, self.user, self.pipe, STEAMAPPS8))
        self.remoteplay = Iface(self.client.call(SC_GET_REMOTEPLAY, C.c_void_p, get_u,
                                                 self.user, self.pipe, STEAMREMOTEPLAY))
        if not (self.steam_user and self.friends):
            return False, "methods-missing", "Steam's user/friends interfaces are missing."
        self.me = self.steam_user.call(USER_GET_STEAMID, C.c_uint64)

        engine = Iface(L.CreateInterface(CLIENTENGINE, None))
        if not engine:
            return False, "methods-missing", "Steam's client engine is missing."
        rcm = self._engine_getter(engine, ENGINE_REMOTE_CLIENT_MANAGER, (C.c_int32,), self.pipe)
        if not rcm:
            return False, "methods-missing", "Steam's Remote Play manager was not found (Steam changed)."
        self.rcm = Iface(rcm, self.mod, scan_vtable(self.mod, rcm))
        log(f"remote play manager: {len(self.rcm.names)} named methods",
            {k: v for k, v in self.rcm.names.items() if "RemotePlay" in k or "PerUser" in k})
        if "BCreateRemotePlayInviteAndSession" not in self.rcm.names:
            return False, "methods-missing", "Steam changed its Remote Play functions."
        sc = self._engine_getter(engine, ENGINE_SHORTCUTS, (C.c_int32, C.c_int32), self.user, self.pipe)
        if sc:
            self.shortcuts = Iface(sc, self.mod, scan_vtable(self.mod, sc))
        log("shortcuts interface:", "ok" if self.can_add_temporary() else "not available")
        self._cb_msg = C.create_string_buffer(32)
        return True, "", ""

    def _engine_getter(self, engine: Iface, slot: int, argtypes, *args) -> int:
        """engine->slot(...) returning an interface – only if slot and result live in Steam's module."""
        vt = Module.obj_ptr(engine.ptr)
        if not vt or not self.mod.end_of(vt):
            log(f"engine object {engine.ptr:#x} has no vtable in steamclient.so (vtable {vt:#x})")
            return 0
        fn = self.mod.ptr(vt + 8 * slot)
        if not fn or not self.mod.end_of(fn):
            log(f"engine slot {slot} does not point into steamclient.so")
            return 0
        got = engine.call(slot, C.c_void_p, argtypes, *args) or 0
        gvt = Module.obj_ptr(got) if got else 0
        if not got or not gvt or not self.mod.end_of(self.mod.ptr(gvt)):
            log(f"engine slot {slot} returned {got:#x}, not an interface of steamclient.so")
            return 0
        return got

    def shutdown(self):
        if self.pipe:
            try:
                if self.user:
                    self.client.call(SC_RELEASE_USER, None, (C.c_int32, C.c_int32), self.pipe, self.user)
                if self.client.call(SC_RELEASE_PIPE, C.c_bool, (C.c_int32,), self.pipe):
                    self.client.call(SC_SHUTDOWN_IF_ALL_CLOSED, C.c_bool)
            except Exception:
                pass
            self.pipe = 0

    # -------------------------------------------------------------- callbacks
    def callbacks(self):
        """Yield (id, payload bytes) of every callback waiting on our pipe."""
        L = self.lib
        while L.Steam_BGetCallback(self.pipe, self._cb_msg):
            _user, cid, pub, cub = struct.unpack_from("<iiQi", self._cb_msg.raw)
            data = C.string_at(pub, cub) if pub and 0 < cub < 1 << 20 else b""
            L.Steam_FreeLastCallback(self.pipe)
            yield cid, data

    # -------------------------------------------------------------- remote play manager
    def create_group(self, app: int) -> bool:
        return bool(self.rcm.named("BCreateRemotePlayGroup", C.c_bool, (C.c_uint32,), app, default=False))

    def local_group(self, app: int) -> int:
        return self.rcm.named("GetLocalRemotePlayTogetherGroupID", C.c_uint32, (C.c_uint32,), app, default=0) or 0

    def guest_id(self, group: int) -> int:
        return self.rcm.named("GetAvailableRemotePlayTogetherGuestID", C.c_uint32, (C.c_uint32,), group,
                              default=0) or 0

    def disband(self, group: int):
        self.rcm.named("DisbandRemotePlayTogetherGroup", None, (C.c_uint32,), group)

    def streaming_active(self) -> bool:
        return bool(self.rcm.named("BIsStreamingSessionActive", C.c_bool, default=False))

    def desktop_streaming(self) -> bool:
        return bool(self.rcm.named("BStreamingDesktopToRemotePlayTogetherEnabled", C.c_bool, default=False))

    def set_desktop_streaming(self, on: bool):
        self.rcm.named("SetStreamingDesktopToRemotePlayTogetherEnabled", None, (C.c_bool,), on)

    def stop_stream(self, session: int):
        self.rcm.named("StopStreamingSession", None, (C.c_uint32,), session)

    def _player_call(self, name: str, restype, scalar_type, scalar, player: list[int]):
        """f(this, RemotePlayPlayer_t player, scalar): `this` and the scalar go in registers,
        the 36-byte struct by value on the stack – reproduced with four unused register args."""
        idx = self.rcm.names[name]
        args = (scalar_type, C.c_uint64, C.c_uint64, C.c_uint64, C.c_uint64) + (C.c_uint64,) * 5
        return self.rcm.call(idx, restype, args, scalar, 0, 0, 0, 0, *player)

    def create_invite(self, steamid: int, guest: int, group: int, app: int) -> bool:
        return bool(self._player_call("BCreateRemotePlayInviteAndSession", C.c_bool, C.c_uint32, app,
                                      player_words(steamid, guest, group)))

    def cancel_invite(self, raw: bytes):
        words = list(struct.unpack("<5Q", raw[:36] + b"\0\0\0\0"))
        if self.rcm.has("CancelRemotePlayInviteAndSession"):
            idx = self.rcm.names["CancelRemotePlayInviteAndSession"]
        else:       # older builds: the unnamed slot between Create… and Join…
            bc, jn = self.rcm.names.get("BCreateRemotePlayInviteAndSession", -9), \
                self.rcm.names.get("JoinRemotePlaySession", -9)
            if jn != bc + 2:
                return
            idx = bc + 1
        self.rcm.call(idx, None, (C.c_uint64,) * 10, 0, 0, 0, 0, 0, *words)

    def set_input(self, raw: bytes, which: str, on: bool):
        name = {"keyboard": "SetPerUserKeyboardInputEnabled", "mouse": "SetPerUserMouseInputEnabled",
                "controller": "SetPerUserControllerInputEnabled"}[which]
        if self.rcm.has(name):
            words = list(struct.unpack("<5Q", raw[:36] + b"\0\0\0\0"))
            self._player_call(name, None, C.c_bool, on, words)

    # -------------------------------------------------------------- friends / game
    def running_game(self) -> int:
        """64-bit game ID Steam shows the signed-in user playing (0: none)."""
        info = C.create_string_buffer(24)
        ok = self.friends.call(FR_GET_GAME_PLAYED, C.c_bool, (C.c_uint64, C.c_void_p), self.me, info)
        return struct.unpack_from("<Q", info.raw)[0] if ok else 0

    def owned(self, apps: list[int]) -> list[int]:
        """The apps of the list this account owns (BIsSubscribedApp)."""
        if not self.apps8:
            return []
        out = []
        for a in apps:
            try:
                if self.apps8.call(APPS8_IS_SUBSCRIBED_APP, C.c_bool, (C.c_uint32,), int(a)):
                    out.append(int(a))
            except Exception:       # noqa: BLE001
                break
        return out

    def app_name(self, app: int) -> str:
        if not self.apps or not app:
            return ""
        for key in (b"name", b"common/name"):
            buf = C.create_string_buffer(256)
            n = self.apps.call(APPS_GET_APP_DATA, C.c_int32, (C.c_uint32, C.c_char_p, C.c_char_p, C.c_int32),
                               app, key, buf, 256)
            if n > 0 and buf.value:
                return buf.value.decode("utf-8", "replace")
        return ""

    def persona(self, sid: int) -> str:
        p = self.friends.call(FR_GET_PERSONA_NAME, C.c_char_p, (C.c_uint64,), sid)
        return (p or b"").decode("utf-8", "replace")

    def friend_list(self) -> list[dict]:
        out = []
        n = self.friends.call(FR_GET_FRIEND_COUNT, C.c_int32, (C.c_int32,), FRIEND_FLAG_IMMEDIATE)
        for i in range(max(0, min(n, 2000))):
            sid = self.friends.call(FR_GET_FRIEND_BY_INDEX, C.c_uint64, (C.c_int32, C.c_int32), i,
                                    FRIEND_FLAG_IMMEDIATE)
            state = self.friends.call(FR_GET_PERSONA_STATE, C.c_int32, (C.c_uint64,), sid)
            info = C.create_string_buffer(24)
            game = ""
            if self.friends.call(FR_GET_GAME_PLAYED, C.c_bool, (C.c_uint64, C.c_void_p), sid, info):
                gid = struct.unpack_from("<Q", info.raw)[0]
                game = self.app_name(gid & 0xFFFFFF) if (gid >> 56) & 0xFF == 0 else ""
                game = game or "?"
            out.append({"steamid": str(sid), "name": self.persona(sid),
                        "state": PERSONA_STATES[state] if 0 <= state < len(PERSONA_STATES) else "offline",
                        "game": game})
        return out

    def chat(self, sid: int, text: str):
        try:
            self.friends.call(FR_REPLY_TO_FRIEND, C.c_bool, (C.c_uint64, C.c_char_p), sid, text.encode())
        except Exception:
            pass

    def sessions(self) -> list[tuple[int, str]]:
        if not self.remoteplay:
            return []
        out = []
        n = self.remoteplay.call(RP_SESSION_COUNT, C.c_uint32)
        for i in range(min(n, 64)):
            sid = self.remoteplay.call(RP_SESSION_ID, C.c_uint32, (C.c_int32,), i)
            if sid:
                nm = self.remoteplay.call(RP_SESSION_NAME, C.c_char_p, (C.c_uint32,), sid)
                out.append((sid, (nm or b"").decode("utf-8", "replace")))
        return out

    # -------------------------------------------------------------- shortcuts
    def can_add_temporary(self) -> bool:
        s = self.shortcuts
        return bool(s) and all(s.has(n) for n in ("AddTemporaryShortcut", "SetShortcutCommandLine",
                                                  "SetShortcutStartDir", "RemoveShortcut"))

    def add_temporary(self, name: str, exe: str, start_dir: str, cmdline: str) -> int:
        s = self.shortcuts
        app = s.named("AddTemporaryShortcut", C.c_uint32, (C.c_char_p, C.c_char_p, C.c_char_p),
                      name.encode(), exe.encode(), b"", default=0) or 0
        if app:
            s.named("SetShortcutStartDir", None, (C.c_uint32, C.c_char_p), app, start_dir.encode())
            if cmdline:
                s.named("SetShortcutCommandLine", None, (C.c_uint32, C.c_char_p), app, cmdline.encode())
        return app

    def remove_shortcut(self, app: int):
        self.shortcuts.named("RemoveShortcut", None, (C.c_uint32,), app)


def shortcut_gameid(app: int) -> int:
    return ((app & 0xFFFFFFFF) << 32) | 0x02000000


def clickable(url: str) -> str:
    url = (url or "").strip()
    return url if not url or "://" in url else "https://" + url


def open_steam_url(url: str) -> bool:
    for cmd in (["steam", url], ["xdg-open", url]):
        if shutil.which(cmd[0]):
            try:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
                return True
            except OSError:
                continue
    return False


# ======================================================================= session logic
class Session:
    """RPW's RemotePlayInviteHandler, condensed: one group per game, invites/links,
    guests from Steam's stream callbacks, per-guest input, ending everything."""

    TICK = 0.2

    def __init__(self, ipc: SteamIPC):
        self.s = ipc
        # the user's setting – survives reset(), the app only sends it once per connection
        self.nonsteam_mode = "window"           # "window": capture the game; "desktop": like RPW; "donor"
        self.reset()
        self.temp: dict | None = self._load_temp()   # {"app", "gameid", "kind", "seen", "since", "name"}

    def reset(self):
        self.group = 0
        self.group_app = 0
        self.group_state = "none"           # none | waiting | ready | failed
        self.group_ticks = 0
        self.group_for_no_game = False
        self.pending: list[dict] = []
        self.invited: list[dict] = []       # {"steamid","guest","group","raw","link","friend"}
        self.guests: list[dict] = []        # {"key","steamid","name","raw","session","keyboard",...}
        self.session_players: dict[int, dict] = {}
        self.session_game = 0
        self.game_gone = 0
        self.desktop = False
        self.next_guest = 1
        self.input_done: set[int] = set()       # donor guests whose input was switched on

    # -------------------------------------------------------------- invites
    def invite(self, steamid: int) -> str:
        """steamid 0: guest link. Returns an error code or ''."""
        gid = self.s.running_game()
        if not gid:
            return "no-game"
        steam_app = (gid >> 56) & 0xFF == 0
        if steam_app:
            app = gid & 0xFFFFFF
        elif self.nonsteam_mode == "window":
            app = (gid >> 32) & 0xFFFFFFFF      # the shortcut's own AppID: Steam captures its window
        else:
            app = 0                             # RPW's way: stream the desktop
        if self.session_game and self.session_game != gid:
            self.end()
        self.session_game = gid
        self.game_gone = 0
        want = (not steam_app) and self.nonsteam_mode == "desktop"
        if self.s.desktop_streaming() != want:
            # a leftover "on" makes Steam capture the whole desktop (PipeWire under Wayland)
            # even for a real Steam game – guests are thrown out or get a still picture
            self.s.set_desktop_streaming(want)
        self.desktop = want
        log(f"{'Steam' if steam_app else 'non-Steam'} game ({self.nonsteam_mode}): app={app} "
            f"desktop streaming={self.s.desktop_streaming()}")
        if self.group_state in ("ready", "failed"):
            live = self.live_group()
            if live and app == self.group_app:
                self.group, self.group_state = live, "ready"
            else:
                self.group_state = "none"
        self.pending.append({"steamid": steamid, "app": app,
                             "as_link": not steam_app and steamid != 0})
        if self.group_state == "none":
            self.group_app = app
            self.group_for_no_game = False
            leftover = self.live_group()
            leftover0 = self.s.local_group(0) if app else 0
            if leftover0 == leftover:
                leftover0 = 0
            in_use = bool(self.guests or self.invited) or self.s.streaming_active()
            if leftover and in_use:
                self.group, self.group_state = leftover, "ready"
            else:
                if not in_use:
                    for g in (leftover, leftover0):
                        if g:
                            self.s.disband(g)
                ok = self.s.create_group(app)
                log(f"BCreateRemotePlayGroup({app}) -> {ok}")
                self.group_state = "waiting"
                self.group_ticks = 0
        self.tick_group()
        return ""

    def live_group(self) -> int:
        g = self.s.local_group(self.group_app)
        if not g and self.group_for_no_game:
            g = self.s.local_group(0)
        return g

    def tick_group(self):
        if self.group_state == "waiting":
            g = self.live_group()
            if not g and self.group_app and self.group_ticks >= 15:
                g = self.s.local_group(0)
                self.group_for_no_game = bool(g)
            if g:
                log(f"group {g} ready after {self.group_ticks} ticks")
                self.group, self.group_state = g, "ready"
            else:
                self.group_ticks += 1
                if self.group_ticks in (5, 12):
                    self.s.create_group(self.group_app)
                if self.group_app and self.group_ticks in (15, 25):
                    self.s.create_group(0)
                if self.group_ticks >= 50:
                    self.group_state = "failed"
                    self.group = self.group or 1
                    emit(event="group-failed",
                         message="Steam didn't create a Remote Play Together group; inviting anyway "
                                 "(guests may only be able to watch).")
        if self.group_state in ("ready", "failed") and self.pending:
            for p in self.pending:
                friend = p["steamid"] != 0
                guest = 0
                if not friend or p["as_link"]:
                    guest = self.s.guest_id(self.group) or self.next_guest
                    self.next_guest = guest + 1
                invitee = GUEST_LINK_STEAMID if (not friend or p["as_link"]) else p["steamid"]
                sent = self.s.create_invite(invitee, guest, self.group, p["app"])
                log(f"invite sid={invitee} guest={guest} group={self.group} app={p['app']} -> {sent}")
                if sent:
                    raw = struct.pack("<QIIQQI", invitee, guest, self.group, 0, 0, 0)
                    self.invited.append({"steamid": invitee, "guest": guest, "group": self.group,
                                         "raw": raw, "link": "",
                                         "friend": p["steamid"] if p["as_link"] else 0})
                else:
                    emit(event="invite", steamid=str(p["steamid"]), guest=guest, result="failed", code=0,
                         message="Steam didn't send the invite. Try again, or restart the game through Steam.")
            self.pending = []

    # -------------------------------------------------------------- callbacks
    def on_callback(self, cid: int, data: bytes):
        if cid == CB_INVITE_RESULT and len(data) >= 48:
            pl = parse_player(data, 0)
            result, = struct.unpack_from("<i", data, 36)
            url = clickable(data[48:48 + 1024].split(b"\0", 1)[0].decode("utf-8", "replace"))
            acct = pl["steamid"] & 0xFFFFFFFF
            friend = 0
            for inv in reversed(self.invited):
                if inv["guest"] == pl["guest"] and (acct == 0) == ((inv["steamid"] & 0xFFFFFFFF) == 0):
                    if url:
                        inv["link"] = url
                    friend = inv.get("friend", 0)
                    break
            if result == 1:
                if friend and url:     # non-Steam game: Steam can't invite, so send the link in chat
                    self.s.chat(friend, f"Join my game: {url}")
                emit(event="invite", steamid=str(friend or (pl["steamid"] if acct else 0)),
                     guest=pl["guest"], result="ok", url=url)
            else:
                emit(event="invite", steamid=str(pl["steamid"] if acct else 0), guest=pl["guest"],
                     result="failed", code=result, message=LAUNCH_RESULTS.get(result, f"code {result}"))
        elif cid == CB_START_STREAM and len(data) >= 40:
            session, = struct.unpack_from("<I", data, 0)
            pl = parse_player(data, 4)
            if pl["steamid"] == 0 or pl["steamid"] == self.s.me:
                return
            self.session_players[session] = pl
            self.sync_guests()
        elif cid == CB_STOP_STREAM and len(data) >= 4:
            session, = struct.unpack_from("<I", data, 0)
            self.guest_left(session)
        elif cid == CB_RP_SESSION_CONNECTED:
            self.sync_guests()
        elif cid == CB_RP_SESSION_DISCONNECTED and len(data) >= 4:
            session, = struct.unpack_from("<I", data, 0)
            self.guest_left(session)

    def sync_guests(self):
        if self.desktop and not self.s.desktop_streaming():
            self.s.set_desktop_streaming(True)
        sessions = list(self.s.sessions()) if self.s.remoteplay else \
            [(sid, "") for sid in self.session_players]
        if self.nonsteam_mode == "donor":
            # guests of the donor game's own Steamworks invites aren't listed by our
            # ISteamRemotePlay: switch their input on from the StartStreamSession callback
            listed = {sid for sid, _c in sessions}
            for sid, pl in self.session_players.items():
                if sid in listed or sid in self.input_done:
                    continue
                self.input_done.add(sid)
                for which in ("keyboard", "mouse", "controller"):
                    self.s.set_input(pl["raw"], which, True)
                log(f"donor guest (session {sid}, guest {pl['guest']}, group {pl['group']}): "
                    f"keyboard, mouse and controller enabled")
        known = {g["session"] for g in self.guests}
        for sid, client in sessions:
            if sid in known or sid not in self.session_players:
                continue
            pl = self.session_players[sid]
            acct = pl["steamid"] & 0xFFFFFFFF
            name = self.s.persona(pl["steamid"]) if acct else ""
            g = {"key": f"{sid}", "session": sid, "steamid": str(pl["steamid"] if acct else 0),
                 "name": name or client or "Steam Link", "raw": pl["raw"],
                 "keyboard": True, "mouse": True, "controller": True, "joined": int(time.time())}
            for which in ("keyboard", "mouse", "controller"):
                self.s.set_input(g["raw"], which, True)
            log(f"guest {g['name']} (session {sid}, guest {pl['guest']}, group {pl['group']}): "
                f"keyboard, mouse and controller enabled")
            self.guests.append(g)
            self.invited = [i for i in self.invited if not (i["guest"] == pl["guest"] and i["group"] == pl["group"]
                                                            and (i["steamid"] & 0xFFFFFFFF) == acct)]
            emit(event="joined", key=g["key"], steamid=g["steamid"], name=g["name"])

    def guest_left(self, session: int):
        for g in list(self.guests):
            if g["session"] == session:
                self.guests.remove(g)
                emit(event="left", key=g["key"], steamid=g["steamid"], name=g["name"])
        self.session_players.pop(session, None)
        self.input_done.discard(session)

    # -------------------------------------------------------------- guests / end
    def set_input(self, key: str, kbd: bool, mouse: bool, ctrl: bool):
        for g in self.guests:
            if g["key"] == key:
                for which, on in (("keyboard", kbd), ("mouse", mouse), ("controller", ctrl)):
                    g[which] = on
                    self.s.set_input(g["raw"], which, on)

    def remove(self, key: str):
        for g in list(self.guests):
            if g["key"] == key:
                self.guests.remove(g)
                self.s.stop_stream(g["session"])
                self.s.cancel_invite(g["raw"])
                emit(event="left", key=g["key"], steamid=g["steamid"], name=g["name"])

    def cancel(self, steamid: int, guest: int):
        for inv in list(self.invited):
            if (inv["steamid"] & 0xFFFFFFFF) == (steamid & 0xFFFFFFFF) and inv["guest"] == guest:
                self.s.cancel_invite(inv["raw"])
                self.invited.remove(inv)

    def end(self):
        for g in self.guests:
            if g["session"]:
                self.s.stop_stream(g["session"])
            self.s.cancel_invite(g["raw"])
        for inv in self.invited:
            self.s.cancel_invite(inv["raw"])
        if self.desktop or self.s.desktop_streaming():
            self.s.set_desktop_streaming(False)
        self.reset()

    # -------------------------------------------------------------- temporary shortcuts
    # the temporary shortcut survives a restart of this helper (it stays in Steam until removed)
    TEMP_FILE = os.path.expanduser("~/.cache/rpt-anywhere/ipc-temp.json")

    def _load_temp(self):
        try:
            with open(self.TEMP_FILE) as fh:
                t = json.load(fh)
            t["since"] = time.time()
            if t.get("kind") == "share":       # screen sharing of 0.6.0–0.6.3: stop its placeholder
                marker = os.path.expanduser("~/.cache/rpt-anywhere/share.stop")
                os.makedirs(os.path.dirname(marker), exist_ok=True)
                open(marker, "w").close()
            return t if t.get("app") and t.get("gameid") else None
        except (OSError, ValueError, TypeError):
            return None

    def _save_temp(self):
        try:
            if self.temp:
                os.makedirs(os.path.dirname(self.TEMP_FILE), exist_ok=True)
                with open(self.TEMP_FILE, "w") as fh:
                    json.dump(self.temp, fh)
            elif os.path.exists(self.TEMP_FILE):
                os.remove(self.TEMP_FILE)
        except OSError:
            pass

    def play(self, spec: dict) -> str:
        if not self.s.can_add_temporary():
            return "This Steam version doesn't let RPT Anywhere start programs."
        self.drop_temp()
        app = self.s.add_temporary(spec.get("name") or "RPT Anywhere", spec["exe"],
                                   spec.get("dir") or os.path.dirname(spec["exe"]), spec.get("args", ""))
        if not app:
            return "Steam didn't add the program."
        gid = shortcut_gameid(app)
        if not open_steam_url(f"steam://rungameid/{gid}"):
            self.s.remove_shortcut(app)
            return "Steam didn't start the program."
        self.temp = {"app": app, "gameid": gid, "kind": spec.get("kind", "play"), "seen": False,
                     "since": time.time(), "name": spec.get("name", "")}
        self._save_temp()
        log(f"temporary shortcut {app} -> steam://rungameid/{gid}")
        emit(event="playing", appid=str(app), gameid=str(gid), kind=self.temp["kind"])
        return ""

    def drop_temp(self):
        if self.temp:
            self.s.remove_shortcut(self.temp["app"])
            self.temp = None
            self._save_temp()

    def tick_temp(self, running: int):
        t = self.temp
        if not t:
            return
        if running == t["gameid"]:
            if not t["seen"]:
                t["seen"] = True
                self._save_temp()
        elif t["seen"] or time.time() - t["since"] > 45:
            if not t["seen"]:
                emit(event="notice", message=f"Steam didn't start {t['name'] or 'the program'}.")
            self.s.remove_shortcut(t["app"])
            self.temp = None
            self._save_temp()

    # -------------------------------------------------------------- status
    def status(self, running: int) -> dict:
        game = None
        if running:
            steam_app = (running >> 56) & 0xFF == 0
            name = self.s.app_name(running & 0xFFFFFF) if steam_app else ""
            if not name and self.temp and running == self.temp["gameid"]:
                name = self.temp["name"]
            game = {"id": str(running), "name": name or "?", "steam": steam_app}
        links = [i for i in self.invited if (i["steamid"] & 0xFFFFFFFF) == 0 and i["link"]]
        return {"event": "status", "game": game,
                "session": bool(self.guests or self.invited),
                "link": links[-1]["link"] if links else "",
                "guests": [{k: g[k] for k in ("key", "steamid", "name", "keyboard", "mouse", "controller",
                                              "joined")} for g in self.guests],
                "waiting": [{"steamid": str(i["steamid"] if i["steamid"] & 0xFFFFFFFF else 0),
                             "guest": i["guest"], "name": "", "link": i["link"]} for i in self.invited]}


# ======================================================================= serve
def serve() -> int:
    ipc = SteamIPC()
    try:
        ok, code, msg = ipc.init()
    except Exception as e:      # noqa: BLE001 – report anything as a clean error line
        ok, code, msg = False, "methods-missing", f"{type(e).__name__}: {e}"
    if not ok:
        emit(event="error", error=code, message=msg)
        return 1
    emit(event="ready", protocol=PROTOCOL, build=BUILD, steamid=str(ipc.me), name=ipc.persona(ipc.me),
         temporary=ipc.can_add_temporary(), lib=ipc.path, methods=len(ipc.rcm.names))
    sess = Session(ipc)
    if ipc.desktop_streaming() and not ipc.streaming_active():
        ipc.set_desktop_streaming(False)        # left over from an earlier screen share
        log("desktop streaming was on – switched off")
    cmds: queue.Queue = queue.Queue()

    def reader():
        for line in sys.stdin:
            cmds.put(line.strip())
        cmds.put("quit")
    threading.Thread(target=reader, daemon=True).start()

    last_running = None
    while True:
        try:
            line = cmds.get(timeout=Session.TICK)
        except queue.Empty:
            line = None
        if line:
            parts = line.split()
            cmd, args = parts[0], parts[1:]
            try:
                if cmd == "quit":
                    emit(event="bye")
                    break
                handle(cmd, args, ipc, sess)
            except Exception as e:      # noqa: BLE001
                emit(event="error", command=cmd, error="exception", message=f"{type(e).__name__}: {e}")
        for cid, data in ipc.callbacks():
            if 1100000 <= cid < 1100100 and cid not in (1100042, 1100035, 1100038, 1100026):
                log(f"callback {cid} ({len(data)} bytes)")       # Remote Play events, for the IPC log
            try:
                sess.on_callback(cid, data)
            except Exception as e:      # noqa: BLE001
                log("callback", cid, "failed:", e)
        sess.tick_group()
        running = ipc.running_game()
        sess.tick_temp(running)
        if sess.session_game and running != sess.session_game:
            sess.game_gone += 1
            if sess.game_gone >= 15:
                sess.end()
                emit(event="notice", message="The game closed, so the session ended.")
        if running != last_running:
            last_running = running
            emit(**sess.status(running))
    sess.drop_temp()
    ipc.shutdown()
    return 0


def handle(cmd: str, args: list[str], ipc: SteamIPC, sess: Session):
    if cmd == "status":
        emit(**sess.status(ipc.running_game()))
    elif cmd == "friends":
        emit(event="friends", friends=ipc.friend_list())
    elif cmd in ("link", "invite"):
        sid = 0
        if cmd == "invite":
            if not args or not args[0].isdigit():
                emit(event="error", command=cmd, error="bad-args", message="invite <steamid64>")
                return
            sid = int(args[0])
        err = sess.invite(sid)
        if err == "no-game":
            emit(event="error", command=cmd, error="no-game", message="Start a game through Steam first.")
    elif cmd == "cancel" and len(args) >= 2:
        sess.cancel(int(args[0]), int(args[1]))
        emit(**sess.status(ipc.running_game()))
    elif cmd == "input" and len(args) >= 4:
        sess.set_input(args[0], args[1] == "1", args[2] == "1", args[3] == "1")
        emit(**sess.status(ipc.running_game()))
    elif cmd == "remove" and args:
        sess.remove(args[0])
        emit(**sess.status(ipc.running_game()))
    elif cmd == "end":
        sess.end()
        emit(event="ended")
    elif cmd == "play" and args:
        spec = json.loads(base64.b64decode(args[0]).decode())
        err = sess.play(spec)
        if err:
            emit(event="error", command="play", error="play-failed", message=err)
    elif cmd == "nonsteam" and args and args[0] in ("window", "desktop", "donor"):
        sess.nonsteam_mode = args[0]
        log(f"non-Steam games: {args[0]} capture")
    elif cmd == "owned":
        try:
            ids = json.loads(base64.b64decode(args[0]).decode()) if args else []
        except (ValueError, TypeError):
            ids = []
        emit(event="owned", apps=ipc.owned(ids))
    elif cmd == "rmshortcut" and args:
        ipc.remove_shortcut(int(args[0]))
        emit(event="notice", message=f"Removed shortcut {args[0]}.")
    else:
        emit(event="error", command=cmd, error="unknown", message=f"unknown command: {cmd}")


def main(argv=None) -> int:
    import faulthandler
    faulthandler.enable(sys.stderr)        # a crash in Steam's code leaves a Python traceback in the log
    argv = sys.argv[1:] if argv is None else argv
    if "--serve" in argv:
        return serve()
    if "--probe" in argv:       # diagnostics: resolve and print the method map, change nothing
        ipc = SteamIPC()
        ok, code, msg = ipc.init()
        print(json.dumps({"ok": ok, "error": code, "message": msg, "me": str(ipc.me),
                          "remote_play_methods": ipc.rcm.names, "shortcut_methods": ipc.shortcuts.names,
                          "running_game": str(ipc.running_game()) if ok else "0"}, indent=1))
        ipc.shutdown()
        return 0 if ok else 1
    print("usage: python3 -m rpt_anywhere.steamipc --serve | --probe")
    return 2


if __name__ == "__main__":
    sys.exit(main())
