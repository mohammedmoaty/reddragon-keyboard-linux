# Copyright © 2026 Mo3ty. All rights reserved.
"""What each key does, and macros, on the Redragon K708.

Key map: 128 codes of 3 bytes per profile, same key order as the LEDs (see k708keys), profile n at n * 0x180.
Codes:  20 modifiers key   |  30 consumer-usage   |  40 power   |  71 macro-slot times   |  20 00 00 nothing
Macros: one table of up to 3072 bytes: aa55, size, count, 10 spare bytes, an offset per macro, then for each
macro its event count (4 bytes) and events of 4 bytes: delay in ms, 09 modifier or 0a key (+80 = press), code.
All of it was checked against the real keyboard by writing, reading back and restoring.
"""
import json, struct, time
from collections import namedtuple
import k708ctl as k
import k708screen as scr
from k708keys import KEYS, LEDS

SIZE, CHUNK = LEDS * 3, 48
MAP_STEP = SIZE
MACRO_BYTES, SLOTS, MAX_EVENTS = 3072, 16, 250
NOTHING = b"\x20\0\0"
FN = 89
EDITABLE = [key[0] for key in KEYS if key[0] != FN]     # losing Fn would lose every Fn shortcut
MODS = {"Ctrl": 1, "Shift": 2, "Alt": 4, "Win": 8}
Loaded = namedtuple("Loaded", "map default macros")

HID = {chr(65 + i): 4 + i for i in range(26)}
HID.update({c: 0x1E + i for i, c in enumerate("1234567890")})
HID.update({"Enter": 0x28, "Esc": 0x29, "Backspace": 0x2A, "Tab": 0x2B, "Space": 0x2C, "-": 0x2D, "=": 0x2E, "[": 0x2F,
            "]": 0x30, "\\": 0x31, ";": 0x33, "'": 0x34, "`": 0x35, ",": 0x36, ".": 0x37, "/": 0x38, "Caps Lock": 0x39})
HID.update({f"F{i}": 0x39 + i for i in range(1, 13)})
HID.update({"Print Screen": 0x46, "Scroll Lock": 0x47, "Pause": 0x48, "Insert": 0x49, "Home": 0x4A, "Page Up": 0x4B,
            "Delete": 0x4C, "End": 0x4D, "Page Down": 0x4E, "→": 0x4F, "←": 0x50, "↓": 0x51, "↑": 0x52, "Num Lock": 0x53,
            "Num /": 0x54, "Num *": 0x55, "Num -": 0x56, "Num +": 0x57, "Num Enter": 0x58})
HID.update({f"Num {i % 10}": 0x58 + i for i in range(1, 11)})
HID.update({"Num .": 0x63, "Menu": 0x65})
HID.update({f"F{i}": 0x68 + i - 13 for i in range(13, 25)})
KEY_NAMES = ["—", *HID]                                 # "—": only the modifiers
MEDIA = {"play": "30cd00", "stop": "30b700", "prev": "30b600", "next": "30b500", "vol_down": "30ea00",
         "vol_up": "30e900", "mute": "30e200", "player": "308301", "calc": "309201", "files": "309401",
         "mail": "308a01", "web": "302302", "web_search": "302102", "web_back": "302402", "web_forward": "302502",
         "web_refresh": "302702", "sleep": "400200", "power": "400100"}
MEDIA = {n: bytes.fromhex(c) for n, c in MEDIA.items()}

# Linux key code -> (event type, code) for recording
EVDEV = {}
for first, names in ((1, ["Esc", *"1234567890-=", "Backspace", "Tab", *"QWERTYUIOP[]", "Enter"]), (30, [*"ASDFGHJKL;'`"]),
                     (43, ["\\", *"ZXCVBNM,./"]), (57, ["Space", "Caps Lock", *[f"F{i}" for i in range(1, 11)]]),
                     (87, ["F11", "F12"]), (99, ["Print Screen"]),
                     (102, ["Home", "↑", "Page Up", "←", "→", "End", "↓", "Page Down", "Insert", "Delete"])):
    EVDEV.update({first + i: (0x0A, HID[n]) for i, n in enumerate(names)})
EVDEV.update({29: (9, 1), 42: (9, 2), 56: (9, 4), 125: (9, 8), 97: (9, 16), 54: (9, 32), 100: (9, 64), 126: (9, 128)})


def key_code(name, mods=0):
    return bytes([0x20, mods, HID.get(name, 0)])


def macro_code(slot, times):
    return bytes([0x71, slot, times])


def parse(code, default):
    """-> (kind, details) for the window; kinds: original, key, media, macro, nothing, other."""
    if code == default:
        return "original", None
    if code == NOTHING:
        return "nothing", None
    if code[0] == 0x20:
        name = next((n for n, u in HID.items() if u == code[2]), "—" if code[2] == 0 else None)
        return ("key", (name, code[1])) if name and code[1] < 16 else ("other", None)
    if code[0] in (0x30, 0x40):
        name = next((n for n, c in MEDIA.items() if c == code), None)
        return ("media", name) if name else ("other", None)
    return ("macro", (code[1], code[2])) if code[0] == 0x71 else ("other", None)


def _read(kb, cmd, base, size):
    out = b"".join(scr.query(kb, cmd, base + o, min(CHUNK, size - o)) for o in range(0, size, CHUNK))
    if len(out) != size:
        raise k.KbError("short reply")
    return out


def _write(kb, cmd, base, data):
    kb.query(k.BEGIN)
    try:
        for o in range(0, len(data), CHUNK):
            scr.query(kb, cmd, base + o, data=data[o:o + CHUNK])
    finally:
        kb.query(k.END)
    time.sleep(.05)


def read_map(kb, profile):
    return _read(kb, scr.MAP_READ, profile * MAP_STEP, SIZE)


def load(kb):
    return Loaded(read_map(kb, kb.profile()), _read(kb, scr.MAP_DEFAULT, 0, SIZE), read_macros(kb))


def write_map(kb, new):
    p = kb.profile()
    old, default = read_map(kb, p), _read(kb, scr.MAP_DEFAULT, 0, SIZE)
    fixed = set(range(LEDS)) - set(EDITABLE)
    if len(new) != SIZE or any(new[i * 3:i * 3 + 3] != old[i * 3:i * 3 + 3] for i in fixed):
        raise k.KbError("refusing to change keys that are not on the keyboard")
    if new == old:
        return
    first = k.BACKUP_DIR / f"keymap-{p}.json"
    if not first.exists():
        first.parent.mkdir(parents=True, exist_ok=True)
        first.write_text(json.dumps({"map": old.hex(), "factory": default.hex()}))
    _write(kb, scr.MAP_WRITE, p * MAP_STEP, new)
    if read_map(kb, p) != new:
        _write(kb, scr.MAP_WRITE, p * MAP_STEP, old)
        raise k.KbError("key functions did not stick; the old ones were put back")


def pack_macros(macros):
    """macros: up to SLOTS lists of (delay ms, type, code); an empty list is a free slot."""
    if len(macros) > SLOTS or any(len(m) > MAX_EVENTS for m in macros):
        raise k.KbError("too many macros or keys")
    at, offsets, body = 16 + 2 * len(macros), [], b""
    for m in macros:
        offsets.append(at + len(body))
        body += struct.pack("<HH", len(m), 0) + b"".join(struct.pack("<HBB", *e) for e in m)
    size = at + len(body)
    if size > MACRO_BYTES:
        raise k.KbError("macros are too long for the keyboard's memory")
    return struct.pack("<HHH10x", 0x55AA, size, len(macros)) + struct.pack(f"<{len(offsets)}H", *offsets) + body


def unpack_macros(data):
    magic, size, count = struct.unpack_from("<HHH", data)
    if magic != 0x55AA or count > 250:
        return []
    out = []
    try:
        for at in struct.unpack_from(f"<{count}H", data, 16):
            n = struct.unpack_from("<H", data, at)[0]
            out.append([struct.unpack_from("<HBB", data, at + 4 + i * 4) for i in range(n)])
    except struct.error:
        return []
    return out


def read_macros(kb):
    head = _read(kb, scr.MACRO_READ, 0, 16)
    magic, size = struct.unpack_from("<HH", head)
    if magic != 0x55AA or not 16 <= size <= MACRO_BYTES:
        return []
    return unpack_macros(_read(kb, scr.MACRO_READ, 0, size))


def write_macros(kb, macros):
    data = pack_macros(macros)
    _write(kb, scr.MACRO_WRITE, 0, data)
    if _read(kb, scr.MACRO_READ, 0, len(data)) != data:
        raise k.KbError("macros did not stick")


class Recorder:
    """Turns key presses into macro events."""
    def __init__(self, timing=True, clock=time.monotonic):
        self.timing, self.clock, self.events, self.held, self.last = timing, clock, [], [], None

    def key(self, evdev, down):
        code = EVDEV.get(evdev)
        if code is None or (code in self.held) == down or (down and len(self.events) + len(self.held) + 2 > MAX_EVENTS):
            return False
        now = self.clock()
        if self.events:                                 # the delay belongs to the event before it
            ms = round((now - self.last) * 1000) if self.timing else 10
            self.events[-1] = (max(5, min(ms, 5000)), *self.events[-1][1:])
        self.last = now
        (self.held.append if down else self.held.remove)(code)
        self.events.append((10, code[0] | (0x80 if down else 0), code[1]))
        return True

    def finish(self):
        """Release whatever is still held, so no key gets stuck."""
        for code in self.held[::-1]:
            self.events.append((10, *code))
        self.held = []
        return self.events
