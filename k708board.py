# Copyright © 2026 Mo3ty. All rights reserved.
"""Key settings, clock and identity of the Redragon K708 (wired).

Config bytes, named after the Windows app's own fields, relative to the active profile:
13 WASD/arrows swap   14 N-key rollover   15 Windows key lock   16 polling rate
Clock (first block only): 23.. sec, min, hour, weekday (0 = Sunday), day, month, year; BCD.
"""
import datetime
from pathlib import Path
import k708ctl as k
import k708screen as scr

PROFILE = 0x00                                        # first block only
PROFILES = 3
SWAP, NKRO, WINLOCK, RATE = 0x13, 0x14, 0x15, 0x16
CLOCK = 0x23
RATES = [1000, 500, 250, 125]                         # stored as the index


def write(kb, base, fields):
    """fields: {offset: bytes}. Only the offsets above can be written."""
    ok = {PROFILE: 1, SWAP: 1, NKRO: 1, WINLOCK: 1, RATE: 1, CLOCK: 7}
    if any(ok.get(o) != len(d) for o, d in fields.items()):
        raise k.KbError("refusing to write unknown settings")
    if RATE in fields and fields[RATE][0] >= len(RATES):
        raise k.KbError("unknown polling rate")
    kb.query(k.BEGIN)
    try:
        for o, d in fields.items():
            kb.query(k.WRITE, base + o, data=d)
    finally:
        kb.query(k.END)
    for o, d in fields.items():
        if kb.read(base + o, len(d)) != d:
            raise k.KbError(f"setting {o:#x} did not stick")


def choose_profile(kb, p):
    if p not in range(PROFILES):
        raise k.KbError("unknown profile")
    write(kb, 0, {PROFILE: bytes([p])})


def read_keys(kb):
    d = kb.read(kb.profile() * k.PROFILE_SIZE + SWAP, 4)
    return {"swap": d[0] != 0, "nkro": d[1] != 0, "winlock": d[2] != 0, "rate": min(d[3], 3)}


def write_keys(kb, want):
    """Write only what differs, so values we don't understand are left as they are."""
    base, now = kb.profile() * k.PROFILE_SIZE, read_keys(kb)
    at = {"swap": SWAP, "nkro": NKRO, "winlock": WINLOCK, "rate": RATE}
    fields = {at[n]: bytes([int(v)]) for n, v in want.items() if now[n] != v}
    if fields:
        write(kb, base, fields)
    return want


def battery(kb):
    """(percent, charging), or None if the keyboard doesn't say."""
    try:
        d = scr.query(kb, scr.BATTERY, length=6)
    except k.KbError:
        return None
    return (d[0], d[1] == 1) if len(d) >= 2 and d[0] <= 100 else None


def clock_bytes(t):
    bcd = lambda n: n // 10 << 4 | n % 10
    return bytes([bcd(t.second), bcd(t.minute), bcd(t.hour), t.isoweekday() % 7,
                  bcd(t.day), bcd(t.month), bcd(t.year % 100)])


def sync_clock(kb):
    t = datetime.datetime.now()
    write(kb, 0, {CLOCK: clock_bytes(t)})
    return t


def usb_info(hidraw, root="/sys"):
    """Identity from the kernel; nothing is sent to the keyboard."""
    def text(p):
        try:
            return p.read_text().strip()
        except OSError:
            return ""

    def firmware(d):
        v = text(d / "bcdDevice")
        return f"{int(v[:2])}.{v[2:]}" if len(v) == 4 else v
    dev = (Path(root) / "class/hidraw" / Path(hidraw).name / "device").resolve()
    usb = next((p for p in dev.parents if (p / "idVendor").exists()), None)
    if usb is None:
        raise k.KbError("USB details not found")
    receiver = next((d for d in Path(root, "bus/usb/devices").glob("*")
                     if (text(d / "idVendor"), text(d / "idProduct")) == ("320f", "511c")), None)
    return {"maker": text(usb / "manufacturer"), "product": text(usb / "product"),
            "id": f"{text(usb / 'idVendor')}:{text(usb / 'idProduct')}", "firmware": firmware(usb),
            "port": usb.name,
            "receiver": firmware(receiver) if receiver else None}
