#!/usr/bin/env python3
# Copyright © 2026 Mo3ty. All rights reserved.
"""k708ctl - lighting control for the Redragon K708 (USB 320f:511b, wired) on Linux.

Speaks the vendor HID protocol ("Evision V2") over /dev/hidraw. No dependencies.

  k708ctl.py info                      find the keyboard (sends nothing)
  k708ctl.py read                      read the current lighting settings
  k708ctl.py backup FILE               save the lighting settings to a file
  k708ctl.py set --mode static --color ff0000 --brightness 4 [--dry-run]
  k708ctl.py restore FILE

Packet, 64 bytes: [0]=04  [1:3]=checksum (sum of bytes 3..63, little endian)
[3]=command  [4]=length  [5:7]=offset  [7]=status (reply)  [8:]=data
"""
import argparse, json, os, select, sys, time
from pathlib import Path

VID, PID = 0x320F, 0x511B
SIZE, REPORT = 64, 4
BEGIN, END, READ, WRITE = 0x01, 0x02, 0x05, 0x06      # the only commands ever sent
PROFILE_SIZE, LIGHT_LEN = 0x40, 8
MAX_BRIGHTNESS = 5          # seen on a real K708 (fw 2.06); OpenRGB documents 4 for its boards
BACKUP_DIR = Path.home() / ".local/share/k708ctl"
# Numbers and names from the K708 Windows app (default_light.json + English strings).
# OpenRGB's Evision V2 numbers do NOT match this keyboard.
MODES = {
    "static": 1, "breathing": 2, "spectrum": 3, "traverse": 4, "rain": 5,
    "ripples": 6, "stars": 7, "reaction": 8, "stream": 9, "corrugated": 10,
    "cartoon": 11, "wave": 12, "serpentine": 13, "roll": 14, "flowers": 15,
    "scan": 16, "surmount": 17, "speed": 18, "custom": 19, "off": 20,
}


class KbError(Exception):
    pass


def packet(cmd, offset=0, length=0, data=b""):
    if cmd not in (BEGIN, END, READ, WRITE):
        raise KbError(f"command {cmd:#x} is not allowed")
    if max(length, len(data)) > SIZE - 8:
        raise KbError("data too long for one packet")
    p = bytearray(SIZE)
    p[0], p[3], p[4] = REPORT, cmd, length or len(data)
    p[5:7] = offset.to_bytes(2, "little")
    p[8:8 + len(data)] = data
    p[1:3] = (sum(p[3:]) & 0xFFFF).to_bytes(2, "little")
    return bytes(p)


def find_device(root="/sys/class/hidraw"):
    """The K708 interface that carries vendor usage ff1c/92 on report 4."""
    for h in sorted(Path(root).glob("hidraw*")):
        try:
            uevent = (h / "device/uevent").read_text()
            desc = (h / "device/report_descriptor").read_bytes()
        except OSError:
            continue
        if f"{VID:08X}:{PID:08X}" in uevent.upper() and bytes.fromhex("061cff0992a1018504") in desc:
            return "/dev/" + h.name
    raise KbError("K708 not found. Connect it with the USB cable (the wireless receiver is not supported).")


class Keyboard:
    def __init__(self, fd, timeout=1.0):
        self.fd, self.timeout = fd, timeout

    def query(self, cmd, offset=0, length=0, data=b""):
        while select.select([self.fd], [], [], 0)[0]:   # drop stale input
            os.read(self.fd, SIZE)
        os.write(self.fd, packet(cmd, offset, length, data))
        deadline = time.monotonic() + self.timeout
        while (left := deadline - time.monotonic()) > 0:
            if not select.select([self.fd], [], [], left)[0]:
                break
            r = os.read(self.fd, SIZE)
            # This interface also reports key presses: skip whatever isn't our reply.
            if len(r) != SIZE or r[0] != REPORT or r[3] != cmd:
                continue
            if int.from_bytes(r[5:7], "little") != offset:
                continue
            if r[7]:
                raise KbError(f"keyboard rejected command {cmd:#x} (status {r[7]:#x})")
            return r[8:8 + r[4]]
        raise KbError(f"no reply to command {cmd:#x}")

    def read(self, offset, length):
        d = self.query(READ, offset, length)
        if len(d) < length:
            raise KbError(f"short reply: {len(d)} of {length} bytes")
        return d[:length]

    def profile(self):
        p = self.read(0, 1)[0]
        if p > 2:
            raise KbError(f"unexpected profile number {p}; stopping")
        return p

    def light(self, profile):
        return self.read(profile * PROFILE_SIZE + 1, LIGHT_LEN)

    def write_light(self, profile, data, trusted=False):
        """trusted: data was read from this keyboard earlier, so put it back as it was."""
        if not trusted:
            check_light(data)
        elif len(data) != LIGHT_LEN:
            raise KbError("wrong settings length")
        self.query(BEGIN)
        try:
            self.query(WRITE, profile * PROFILE_SIZE + 1, data=data)
        finally:
            self.query(END)
        time.sleep(0.05)
        got = self.light(profile)
        if got != data:
            raise KbError(f"verification failed: wrote {data.hex(' ')}, read {got.hex(' ')}")


def check_light(d):
    if len(d) != LIGHT_LEN or d[0] not in MODES.values() or d[1] > MAX_BRIGHTNESS or d[2] > 5 or d[3] > 1:
        raise KbError(f"refusing to write unexpected settings: {bytes(d).hex(' ')}")


def describe(d):
    name = next((n for n, v in MODES.items() if v == d[0]), f"unknown {d[0]:#x}")
    return (f"mode={name} brightness={d[1]}/{MAX_BRIGHTNESS} speed={5 - d[2]}/5 direction={d[3]} "
            f"random={'on' if d[4] else 'off'} color=#{d[5:8].hex()}   raw: {d.hex(' ')}")


def apply(old, a):
    d = bytearray(old)
    if a.mode:
        d[0] = MODES[a.mode]
    if a.brightness is not None:
        d[1] = a.brightness
    if a.speed is not None:
        d[2] = 5 - a.speed            # the keyboard stores 0 as fastest
    if a.direction is not None:
        d[3] = a.direction
    if a.color is not None:
        d[4], d[5:8] = 0, a.color
    if a.random:
        d[4] = 0xFF
    return bytes(d)


def color(s):
    b = bytes.fromhex(s.lstrip("#"))
    if len(b) != 3:
        raise ValueError
    return b


def save(path, profile, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x") as f:        # never overwrite a backup
        json.dump({"device": "320f:511b", "profile": profile, "light": data.hex()}, f)


def load(path):
    j = json.loads(Path(path).read_text())
    data = bytes.fromhex(j["light"])
    if j.get("device") != "320f:511b" or j["profile"] not in (0, 1, 2):
        raise KbError("not a K708 backup file")
    if len(data) != LIGHT_LEN:
        raise KbError("wrong settings length")
    return j["profile"], data


def main(argv=None):
    ap = argparse.ArgumentParser(description="Redragon K708 lighting control")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    sub.add_parser("read")
    for n in ("backup", "restore"):
        sub.add_parser(n).add_argument("file")
    s = sub.add_parser("set")
    s.add_argument("--mode", choices=MODES)
    s.add_argument("--brightness", type=int, choices=range(MAX_BRIGHTNESS + 1))
    s.add_argument("--speed", type=int, choices=range(6), help="0 slowest, 5 fastest")
    s.add_argument("--direction", type=int, choices=(0, 1))
    s.add_argument("--color", type=color, metavar="RRGGBB")
    s.add_argument("--random", action="store_true")
    s.add_argument("--dry-run", action="store_true", help="read, show the change, write nothing")
    a = ap.parse_args(argv)
    fd = None
    try:
        path = find_device()
        if a.cmd == "info":
            ok = os.access(path, os.R_OK | os.W_OK)
            print(f"K708 (wired) at {path}, access: {'ok' if ok else 'denied, install the udev rule'}")
            return 0
        fd = os.open(path, os.O_RDWR)
        kb = Keyboard(fd)
        if a.cmd == "restore":
            p, new = load(a.file)
            kb.write_light(p, new, trusted=True)
            print("restored:", describe(new))
            return 0
        p = kb.profile()
        old = kb.light(p)
        print(f"profile {p + 1}: {describe(old)}")
        if a.cmd == "backup":
            save(Path(a.file), p, old)
            print("saved", a.file)
        elif a.cmd == "set":
            new = apply(old, a)
            check_light(new)
            print("new:      ", describe(new))
            if a.dry_run:
                print("dry run, nothing written")
            elif new != old:
                b = BACKUP_DIR / f"backup-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10**6}.json"
                save(b, p, old)
                print("backup:   ", b)
                kb.write_light(p, new)
                print("done, verified")
        return 0
    except PermissionError as e:
        print(f"error: no permission for {e.filename}; install the udev rule", file=sys.stderr)
    except (KbError, OSError, ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
    finally:
        if fd is not None:
            os.close(fd)
    return 1


if __name__ == "__main__":
    sys.exit(main())
