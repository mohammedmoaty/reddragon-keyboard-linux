# Copyright © 2026 Mo3ty. All rights reserved.
"""Lights that follow the computer's sound: a bar per group of columns, like the Windows app's audio mode.

The frames go to the keyboard's live-colour command and are not stored; only the lighting mode is changed,
and it is put back when this stops.
"""
import colorsys, math, struct, subprocess, threading
import k708ctl as k
import k708keys as keys
import k708screen as scr

MODE = 21                       # the Windows app's audio mode
RATE, WINDOW, STEP = 11025, 1024, 512
BANDS = 12
FREQS = [70 * (4500 / 70) ** (i / (BANDS - 1)) for i in range(BANDS)]
COEFF = [2 * math.cos(2 * math.pi * f / RATE) for f in FREQS]
HANN = [(.5 - .5 * math.cos(2 * math.pi * i / WINDOW)) / 32768 for i in range(WINDOW)]
RECORD = ["pw-record", "-P", "{ stream.capture.sink=true }", "--rate", str(RATE), "--channels", "1", "--format", "s16",
          "--latency", str(STEP), "-"]


def levels(samples):
    """Loudness of each band, 0..1."""
    x = [s * h for s, h in zip(samples, HANN)]
    out = []
    for c in COEFF:                                     # Goertzel: one frequency at a time
        a = b = 0.0
        for v in x:
            a, b = v + c * a - b, a
        power = max(a * a + b * b - c * a * b, 0) / (WINDOW / 4) ** 2
        out.append(min(max((10 * math.log10(power + 1e-9) + 58) / 46, 0), 1))
    return out


def frame(level):
    """Colours for all keys: bars rising from the bottom row."""
    out = bytearray(keys.SIZE)
    for led, _, x, y, w in keys.KEYS:
        band = min(int((x + w / 2) / keys.WIDTH * BANDS), BANDS - 1)
        lit = min(max(level[band] * 6 - (5 - round(y)), 0), 1)
        if lit:
            rgb = colorsys.hsv_to_rgb(band / BANDS * .85, 1, lit)
            out[led * 3:led * 3 + 3] = bytes(round(v * 255) for v in rgb)
    return bytes(out)


def show(kb, colors):
    for o in range(0, keys.SIZE, keys.CHUNK):
        scr.query(kb, scr.LIVE_COLORS, o, data=colors[o:o + keys.CHUNK], timeout=.5)


class AudioLight:
    def __init__(self, with_keyboard, failed, command=RECORD):
        self.with_keyboard, self.failed, self.command = with_keyboard, failed, command
        self.stopping, self.proc, self.before = threading.Event(), None, None
        self.thread = threading.Thread(target=self.work, daemon=True)
        self.thread.start()

    def stop(self):
        """Ends the thread; the old lighting is back when this returns."""
        self.stopping.set()
        if self.proc:
            self.proc.terminate()
        self.thread.join(5)

    def begin(self, kb):
        p = kb.profile()
        self.before = p, kb.light(p)
        kb.write_light(p, bytes([MODE, self.before[1][1] or k.MAX_BRIGHTNESS]) + self.before[1][2:], trusted=True)

    def work(self):
        error = None
        try:
            self.proc = subprocess.Popen(self.command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.with_keyboard(self.begin)
            samples, level = [0] * WINDOW, [0.0] * BANDS
            while not self.stopping.is_set():
                raw = self.proc.stdout.read(STEP * 2)
                if len(raw) < STEP * 2:
                    if not self.stopping.is_set():
                        raise k.KbError("sound capture stopped")
                    break
                samples = samples[STEP:] + list(struct.unpack(f"<{STEP}h", raw))
                level = [max(new, old - .12) for new, old in zip(levels(samples), level)]
                self.with_keyboard(lambda kb: show(kb, frame(level)))
        except Exception as e:
            error = e
        if self.proc:
            self.proc.terminate()
            self.proc.wait()
            self.proc.stdout.close()
        if self.before:
            try:
                self.with_keyboard(lambda kb: kb.write_light(*self.before, trusted=True))
            except Exception as e:
                error = error or e
        if error:
            self.failed(error)
