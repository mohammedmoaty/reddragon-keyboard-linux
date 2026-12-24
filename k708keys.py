# Copyright © 2026 Mo3ty. All rights reserved.
"""One colour per key on the Redragon K708. The keyboard keeps 128 RGB triples, one per LED.

LED = row * 16 + column; confirmed by the key map (command 07) and LED table (1b) read from the keyboard.
"""
import json
import k708ctl as k
import k708screen as scr

LEDS = 128
SIZE = LEDS * 3
GROUP = 0x19                    # config byte: which set of custom colours is shown
CHUNK = 48


def _row(y, led, *keys):
    """keys: (label, width) or (label, width, gap before) or None for an LED position without a key."""
    x, out = 0, []
    for key in keys:
        if key:
            label, width, gap = (*key, 0)[:3]
            out.append((led, label, x + gap, y, width))
            x += gap + width
        led += 1
    return out


def _ones(text):
    return [(c, 1) for c in text]


KEYS = [                        # (led, label, x, y, width), in key widths
    *_row(0, 0, ("Esc", 1), *[(f"F{i}", 1, .25 if i in (1, 5, 9) else 0) for i in range(1, 13)]),
    *_row(1.2, 16, *_ones("`1234567890-="), ("Back", 2), ("Ins", 1, .25)),
    *_row(2.2, 32, ("Tab", 1.5), *_ones("QWERTYUIOP[]"), ("\\", 1.5), ("Del", 1, .25)),
    *_row(3.2, 48, ("Caps", 1.75), *_ones("ASDFGHJKL;'"), None, ("Enter", 2.25), ("PgUp", 1, .25)),
    *_row(4.2, 64, ("Shift", 2.25), None, *_ones("ZXCVBNM,./"), None, ("Shift", 1.75), ("↑", 1, .1)),
    *_row(5.2, 80, ("Ctrl", 1.25), ("Win", 1.25), ("Alt", 1.25), None, None, ("Space", 6.25), None, ("Alt", 1), None,
          ("Fn", 1), ("Ctrl", 1), ("←", 1, .1), ("↓", 1), ("→", 1)),
    (94, "PgDn", 15.25, 4.2, 1),
]
WIDTH, HEIGHT = 16.25, 6.2
WASD = [34, 49, 50, 51]
ARROWS = [78, 91, 92, 93]


def _base(kb):
    group = kb.read(kb.profile() * k.PROFILE_SIZE + GROUP, 1)[0]
    if group > 2:
        raise k.KbError(f"unexpected colour set {group}")
    return group * 0x200


def _read(kb, base):
    d = b"".join(scr.query(kb, scr.COLORS_READ, base + o, CHUNK) for o in range(0, SIZE, CHUNK))
    if len(d) != SIZE:
        raise k.KbError("short reply while reading key colours")
    return d


def read(kb):
    return _read(kb, _base(kb))


def write(kb, colors):
    """Store the colours, check them, then switch the lighting to them. Returns the lighting settings."""
    if len(colors) != SIZE:
        raise k.KbError("wrong number of key colours")
    base, p = _base(kb), kb.profile()
    old = _read(kb, base)
    first = k.BACKUP_DIR / f"key-colors-{base // 0x200}.json"
    if not first.exists():                              # the colours before this program changed them
        first.parent.mkdir(parents=True, exist_ok=True)
        first.write_text(json.dumps({"colors": old.hex()}))
    kb.query(k.BEGIN)
    try:
        for o in range(0, SIZE, CHUNK):
            scr.query(kb, scr.COLORS_WRITE, base + o, data=colors[o:o + CHUNK])
    finally:
        kb.query(k.END)
    if _read(kb, base) != colors:
        raise k.KbError("key colours did not stick")
    light = kb.light(p)
    new = bytes([k.MODES["custom"], light[1] or k.MAX_BRIGHTNESS]) + light[2:]
    if new != light:
        kb.write_light(p, new, trusted=True)
    return new
