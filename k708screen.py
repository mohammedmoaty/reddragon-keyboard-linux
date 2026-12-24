#!/usr/bin/env python3
# Copyright © 2026 Mo3ty. All rights reserved.
"""Screen support for the Redragon K708 (240x135 TFT, wired).

  k708screen.py info                          screen size and current settings (read only)
  k708screen.py preview FILE OUT.png          show what would be uploaded, sends nothing
  k708screen.py upload FILE [--fit cover|contain|stretch]
  k708screen.py original                      put the first saved screen settings back

FILE is any picture, or an animated GIF. Uploading REPLACES the picture stored in the
keyboard; the protocol has no known way to read the old one back.

Sequence used by the Windows app: 01 begin, 01 + 06 settings + 02, 23 prepare,
21 data (24-bit offset, 56 bytes each), 02 end. Pixels are RGB565, high byte first.
"""
import argparse, json, os, sys
from dataclasses import dataclass
from PIL import Image, ImageOps, ImageSequence
from PIL.PngImagePlugin import PngInfo
import k708ctl as k

CAPS, SCREEN_PREPARE, SCREEN_DATA = 0x03, 0x23, 0x21
BLOCK, CHUNK, APP_MAX_FRAMES = 0x8000, 56, 50
AT_MODE, AT_INTERVAL = 0x21, 0x2B              # config offsets: [mode, frame count], interval ms (LE)
PICTURE, ANIMATION = 1, 2
SAVED = "screen-original.json"


@dataclass
class Screen:
    width: int
    height: int
    max_frames: int

    @property
    def frame_bytes(self):
        return -(-self.width * self.height * 2 // BLOCK) * BLOCK


COLORS_READ, COLORS_WRITE = 0x0A, 0x0B                # one colour per key, see k708keys
LIVE_COLORS = 0x12                                    # not stored, see k708audio
MAP_DEFAULT, MAP_READ, MAP_WRITE = 0x07, 0x08, 0x09   # what each key does, see k708map
MACRO_READ, MACRO_WRITE = 0x14, 0x15
BATTERY = 0x1A                                        # read only: percent, state (1 = charging)


def raw_packet(cmd, offset=0, length=0, data=b""):
    if cmd not in (CAPS, SCREEN_PREPARE, SCREEN_DATA, BATTERY, COLORS_READ, COLORS_WRITE, LIVE_COLORS,
                   MAP_DEFAULT, MAP_READ, MAP_WRITE, MACRO_READ, MACRO_WRITE):
        raise k.KbError(f"command {cmd:#x} is not allowed")
    p = bytearray(k.SIZE)
    p[0], p[3], p[4] = k.REPORT, cmd, length or len(data)
    p[5:8] = offset.to_bytes(3, "little")
    p[8:8 + len(data)] = data
    p[1:3] = (sum(p[3:]) & 0xFFFF).to_bytes(2, "little")
    return bytes(p)


def query(kb, cmd, offset=0, length=0, data=b"", timeout=2.0):
    import select, time
    while select.select([kb.fd], [], [], 0)[0]:
        os.read(kb.fd, k.SIZE)
    os.write(kb.fd, raw_packet(cmd, offset, length, data))
    end = time.monotonic() + timeout
    while (left := end - time.monotonic()) > 0:
        if not select.select([kb.fd], [], [], left)[0]:
            break
        r = os.read(kb.fd, k.SIZE)
        if len(r) != k.SIZE or r[0] != k.REPORT or r[3] != cmd:
            continue                                   # key presses share this interface
        if r[7] in (0xFE, 0xFF):
            raise k.KbError(f"keyboard rejected command {cmd:#x} at {offset:#x}")
        if int.from_bytes(r[5:7], "little") != offset & 0xFFFF:
            continue
        return r[8:8 + r[4]]
    raise k.KbError(f"no reply to command {cmd:#x} at {offset:#x}")


def screen(kb):
    c = query(kb, CAPS, 0, 0x25)
    if len(c) < 0x25 or c[:2] != b"\xaa\x55":
        raise k.KbError("unexpected capabilities reply")
    s = Screen(c[31], c[32], min(c[35], APP_MAX_FRAMES))
    if (s.width, s.height) != (240, 135) or s.max_frames < 1:
        raise k.KbError(f"unexpected screen {s.width}x{s.height}; only the 240x135 K708 is supported")
    return s


def fit_image(im, size, fit="cover"):
    im = ImageOps.exif_transpose(im).convert("RGBA")
    flat = Image.new("RGBA", im.size, "black")
    im = Image.alpha_composite(flat, im).convert("RGB")
    if fit == "cover":
        return ImageOps.fit(im, size, Image.Resampling.LANCZOS)
    if fit == "contain":
        return ImageOps.pad(im, size, Image.Resampling.LANCZOS, color="black")
    return im.resize(size, Image.Resampling.LANCZOS)


def load_frames(path, s, fit="cover"):
    """Return ([RGB images], interval in ms). Long animations are thinned out evenly."""
    with Image.open(path) as im:
        total = getattr(im, "n_frames", 1)
        n = min(total, s.max_frames)
        keep = {i * total // n for i in range(n)}
        frames, length = [], 0
        for i, f in enumerate(ImageSequence.Iterator(im)):
            length += f.info.get("duration", 100) or 100
            if i in keep:
                frames.append(fit_image(f.copy(), (s.width, s.height), fit))
    return frames, max(20, min(5000, round(length / len(frames)))) if total > 1 else 100


HI = [[(r & 0xF8) | (g >> 5) for g in range(256)] for r in range(256)]
LO = [[((g & 0x1C) << 3) | (b >> 3) for b in range(256)] for g in range(256)]


def encode(im, s):
    """RGB565, high byte first, padded to whole 32 KiB blocks."""
    raw = im.tobytes()
    r, g, b = raw[0::3], raw[1::3], raw[2::3]
    out = bytearray(s.frame_bytes)
    n = len(r)
    out[0:2 * n:2] = bytes(HI[x][y] for x, y in zip(r, g))
    out[1:2 * n:2] = bytes(LO[y][z] for y, z in zip(g, b))
    return bytes(out)


def settings(kb):
    return kb.read(AT_MODE, 2), kb.read(AT_INTERVAL, 2)


def write_settings(kb, mode_count, interval):
    """Only these four bytes: the clock and lighting next to them stay untouched."""
    kb.query(k.BEGIN)
    try:
        kb.query(k.WRITE, AT_MODE, data=mode_count)
        kb.query(k.WRITE, AT_INTERVAL, data=interval)
    finally:
        kb.query(k.END)
    if settings(kb) != (mode_count, interval):
        raise k.KbError("screen settings did not stick")


def save_original(kb):
    path = k.BACKUP_DIR / SAVED
    if not path.exists():
        a, b = settings(kb)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"mode_count": a.hex(), "interval": b.hex()}))


def restore_original(kb):
    path = k.BACKUP_DIR / SAVED
    if not path.exists():
        raise k.KbError("no saved screen settings")
    j = json.loads(path.read_text())
    a, b = bytes.fromhex(j["mode_count"]), bytes.fromhex(j["interval"])
    if len(a) != 2 or len(b) != 2:
        raise k.KbError("damaged screen settings file")
    write_settings(kb, a, b)


def copy_file():
    return k.BACKUP_DIR / "on-keyboard.png"


def save_copy(frames, interval):
    """Keep what was uploaded: the picture can't be read back from the keyboard. Frames are stacked in one PNG."""
    w, h = frames[0].size
    sheet = Image.new("RGB", (w, h * len(frames)))
    for i, f in enumerate(frames):
        sheet.paste(f, (0, i * h))
    info = PngInfo()
    info.add_text("interval", str(interval))
    copy_file().parent.mkdir(parents=True, exist_ok=True)
    sheet.save(copy_file(), pnginfo=info)


def current(kb, s):
    """(frames, interval) now on the keyboard, or None if something else uploaded it."""
    mode_count, interval = settings(kb)
    try:
        with Image.open(copy_file()) as im:
            ms = int(im.text["interval"])
            sheet = im.convert("RGB")
    except (OSError, ValueError, KeyError, AttributeError):
        return None
    n = sheet.height // s.height
    if sheet.size != (s.width, s.height * n) or (n, ms) != (mode_count[1], int.from_bytes(interval, "little")):
        return None
    return [sheet.crop((0, i * s.height, s.width, (i + 1) * s.height)) for i in range(n)], ms


def upload(kb, frames, interval=100, progress=lambda done, total: None):
    s = screen(kb)
    if not 1 <= len(frames) <= s.max_frames:
        raise k.KbError(f"{len(frames)} frames; the limit is {s.max_frames}")
    if any(f.size != (s.width, s.height) or f.mode != "RGB" for f in frames):
        raise k.KbError("frames have the wrong size")
    data = b"".join(encode(f, s) for f in frames)
    save_original(kb)
    copy_file().unlink(missing_ok=True)                 # wrong from here on, until the upload is complete
    kb.query(k.BEGIN)
    try:
        write_settings(kb, bytes([ANIMATION if len(frames) > 1 else PICTURE, len(frames)]),
                       interval.to_bytes(2, "little"))
        query(kb, SCREEN_PREPARE, timeout=15)          # may erase flash, so allow time
        for off in range(0, len(data), CHUNK):
            query(kb, SCREEN_DATA, off, data=data[off:off + CHUNK], timeout=5)
            progress(min(off + CHUNK, len(data)), len(data))
    finally:
        kb.query(k.END)
    save_copy(frames, interval)


def main():
    ap = argparse.ArgumentParser(description="Redragon K708 screen")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info")
    sub.add_parser("original")
    for n in ("preview", "upload"):
        p = sub.add_parser(n)
        p.add_argument("file")
        p.add_argument("--fit", choices=("cover", "contain", "stretch"), default="cover")
        if n == "preview":
            p.add_argument("out")
    a = ap.parse_args()
    fd = None
    try:
        if a.cmd == "preview":
            frames, ms = load_frames(a.file, Screen(240, 135, APP_MAX_FRAMES), a.fit)
            frames[0].save(a.out)
            print(f"{len(frames)} frame(s), {ms} ms, first one saved to {a.out}")
            return 0
        fd = os.open(k.find_device(), os.O_RDWR)
        kb = k.Keyboard(fd)
        s = screen(kb)
        if a.cmd == "info":
            m, i = settings(kb)
            print(f"screen {s.width}x{s.height}, up to {s.max_frames} frames; "
                  f"mode={m[0]} frames={m[1]} interval={int.from_bytes(i, 'little')}ms")
        elif a.cmd == "original":
            restore_original(kb)
            print("screen settings restored")
        else:
            frames, ms = load_frames(a.file, s, a.fit)
            upload(kb, frames, ms, lambda d, t: print(f"\r{d * 100 // t}%", end="", flush=True))
            print(f"\ndone: {len(frames)} frame(s)")
        return 0
    except (k.KbError, OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    finally:
        if fd is not None:
            os.close(fd)


if __name__ == "__main__":
    sys.exit(main())
