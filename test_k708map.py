# Copyright © 2026 Mo3ty. All rights reserved.
"""Key functions, macros, profiles and sound lights; simulated keyboard only."""
import math, socket, sys, tempfile, time, unittest
from pathlib import Path
import k708audio as a, k708board as b, k708ctl as k, k708keys as keys, k708map as m, test_k708screen as t


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.addCleanup(setattr, k, "BACKUP_DIR", k.BACKUP_DIR); k.BACKUP_DIR = Path(d.name) / "b"
        x, y = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET); self.addCleanup(x.close); self.addCleanup(y.close)
        self.f = t.FakeScreen(y); self.f.start(); self.s = x; self.kb = k.Keyboard(x.fileno())

    def test_codes(self):
        D = bytes.fromhex("200004")
        self.assertEqual(m.key_code("C", 1).hex(), "200106")            # Ctrl+C, as in the Windows app's table
        self.assertEqual((m.HID["F12"], m.HID["0"], m.HID["F13"], m.HID["Num 0"]), (0x45, 0x27, 0x68, 0x62))
        for code, want in ((D, ("original", None)), (m.key_code("—", 2), ("key", ("—", 2))), (m.key_code("Z", 9), ("key", ("Z", 9))),
                           (m.NOTHING, ("nothing", None)), (m.MEDIA["mute"], ("media", "mute")), (m.macro_code(3, 7), ("macro", (3, 7))),
                           (b"\xa0\x2a\0", ("other", None))):
            self.assertEqual(m.parse(code, D), want)

    def test_map_goes_to_active_profile_only(self):
        self.f.mem[0] = 1; old = bytes(self.f.maps)
        new = bytearray(m.read_map(self.kb, 1)); new[49 * 3:50 * 3] = m.MEDIA["mute"]
        m.write_map(self.kb, bytes(new))
        self.assertEqual(self.f.maps, old[:384] + new + old[768:]); self.assertTrue((k.BACKUP_DIR / "keymap-1.json").exists())

    def test_fn_and_ghost_keys_protected(self):
        for led in (m.FN, 95, 127):
            new = bytearray(m.read_map(self.kb, 0)); new[led * 3] ^= 1; n = len(self.f.log)
            with self.assertRaises(k.KbError): m.write_map(self.kb, bytes(new))
            self.assertNotIn(9, self.f.log[n:])

    def test_macros(self):
        self.assertEqual(m.read_macros(self.kb), [])
        one = [[(10, 0x8A, 4), (300, 0x0A, 4)], [], [(5, 0x89, 1), (5, 0x09, 1)]]
        m.write_macros(self.kb, one); self.assertEqual(m.read_macros(self.kb), [[tuple(e) for e in x] for x in one])
        # same bytes the real keyboard stored and returned
        self.assertEqual(m.pack_macros([[(10, 0x8A, 4), (10, 0x0A, 4)]]).hex(), "aa551e00010000000000000000000000" "1200" "02000000" "0a008a04" "0a000a04")
        for bad in ([[]] * 17, [[(1, 10, 4)] * 251], [[(1, 10, 4)] * 250] * 4):
            with self.assertRaises(k.KbError): m.pack_macros(bad)
        for junk in (b"\xaa\x55\xff\x0b\x05\0" + b"\xff" * 40, b"\xff" * 64): self.assertEqual(m.unpack_macros(junk), [])

    def test_recorder(self):
        now = iter([0, .1, .25, .3]); r = m.Recorder(clock=lambda: next(now))
        self.assertTrue(r.key(42, True)); self.assertFalse(r.key(42, True)); r.key(30, True); r.key(30, False); self.assertFalse(r.key(9999, True))
        self.assertEqual(r.finish(), [(100, 0x89, 2), (150, 0x8A, 4), (10, 0x0A, 4), (10, 0x09, 2)])    # Shift released at the end

    def test_profile(self):
        b.choose_profile(self.kb, 2); self.assertEqual(self.f.mem[0], 2)
        with self.assertRaises(k.KbError): b.choose_profile(self.kb, 3)

    def test_sound_levels(self):
        tone = [int(12000 * math.sin(2 * math.pi * a.FREQS[6] * i / a.RATE)) for i in range(a.WINDOW)]
        v = a.levels(tone); self.assertEqual(v.index(max(v)), 6); self.assertGreater(v[6], .7); self.assertEqual(a.levels([0] * a.WINDOW), [0] * a.BANDS)
        self.assertEqual(a.frame([0] * a.BANDS), bytes(384)); self.assertTrue(all(any(a.frame([1] * a.BANDS)[x[0]*3:x[0]*3+3]) for x in keys.KEYS))

    def audio(self, code):
        errors = []; light = bytes(self.f.mem[1:9])
        return a.AudioLight(lambda fn: fn(self.kb), errors.append, [sys.executable, "-c", code]), errors, light

    def test_audio_runs_and_restores(self):
        x, errors, light = self.audio("import sys,time\nwhile 1: sys.stdout.buffer.write(bytes([0,64,0,192])*2048); sys.stdout.flush(); time.sleep(.02)")
        time.sleep(1); self.assertEqual(self.f.mem[1], a.MODE); self.assertIn(0x12, self.f.log)
        x.stop(); self.assertEqual((bytes(self.f.mem[1:9]), errors, x.thread.is_alive()), (light, [], False))

    def test_audio_failure_restores(self):
        x, errors, light = self.audio("pass"); x.thread.join(5)
        self.assertEqual((len(errors), bytes(self.f.mem[1:9])), (1, light))


if __name__ == "__main__":
    unittest.main()
