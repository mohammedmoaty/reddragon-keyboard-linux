# Copyright © 2026 Mo3ty. All rights reserved.
"""Per-key colours, simulated keyboard only."""
import json, socket, tempfile, unittest
from pathlib import Path
import k708ctl as k, k708keys as c, test_k708screen as t


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.addCleanup(setattr, k, "BACKUP_DIR", k.BACKUP_DIR); k.BACKUP_DIR = Path(d.name) / "b"
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET); self.addCleanup(a.close); self.addCleanup(b.close)
        self.f = t.FakeScreen(b); self.f.mem[c.GROUP] = 0; self.f.start(); self.s = a; self.kb = k.Keyboard(a.fileno())

    def test_layout(self):
        leds = [x[0] for x in c.KEYS]; at = {x[1]: x[0] for x in c.KEYS}
        self.assertEqual((len(leds), len(set(leds))), (81, 81))
        # LEDs of these keys as read from the real keyboard's own key map
        for key, led in {"Esc": 0, "F12": 12, "`": 16, "Back": 29, "Ins": 30, "Tab": 32, "\\": 45, "Del": 46, "Caps": 48, "'": 59,
                         "Enter": 61, "PgUp": 62, "Z": 66, "/": 75, "↑": 78, "Win": 81, "Space": 85, "Fn": 89, "→": 93, "PgDn": 94}.items():
            self.assertEqual(at[key], led, key)
        self.assertEqual([next(x[1] for x in c.KEYS if x[0] == n) for n in c.WASD + c.ARROWS], list("WASD↑←↓→"))
        for a in c.KEYS:
            self.assertLessEqual(a[2] + a[4], c.WIDTH)
            for b in c.KEYS:
                if a[0] < b[0] and abs(a[3] - b[3]) < 1: self.assertTrue(a[2] + a[4] <= b[2] + 1e-9 or b[2] + b[4] <= a[2] + 1e-9, (a, b))

    def test_write_and_switch_mode(self):
        old = bytes(self.f.colors); light = self.kb.light(0); want = bytes(range(256)) + bytes(128)
        new = c.write(self.kb, want)
        self.assertEqual(self.f.colors[:c.SIZE], want); self.assertEqual(self.f.colors[c.SIZE:], old[c.SIZE:])
        self.assertEqual((new[0], self.kb.light(0), new[2:]), (19, new, light[2:])); self.assertEqual(c.read(self.kb), want)
        c.write(self.kb, bytes(c.SIZE))       # the first colours stay saved
        self.assertEqual(json.loads((k.BACKUP_DIR / "key-colors-0.json").read_text())["colors"], old[:c.SIZE].hex())

    def test_wrong_size_sends_nothing(self):
        with self.assertRaises(k.KbError): c.write(self.kb, b"\0" * 10)
        self.assertEqual(self.f.log, [])


if __name__ == "__main__":
    unittest.main()
