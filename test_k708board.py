# Copyright © 2026 Mo3ty. All rights reserved.
"""Key settings, clock and texts; simulated keyboard only."""
import datetime, socket, string, unittest
from unittest import mock
import k708ctl as k, k708board as b, k708_i18n as i, test_k708ctl as t


class T(unittest.TestCase):
    def kb(self, **kw):
        x, y = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(x.close); self.addCleanup(y.close); self.s = x
        f = t.FakeKb(y, **kw); f.mem[0x14] = 0xFF; f.start(); return k.Keyboard(x.fileno(), timeout=.3), f

    def test_only_changed_bytes_are_written(self):
        kb, f = self.kb(); before = bytes(f.mem)
        self.assertEqual(b.read_keys(kb), {"swap": False, "nkro": True, "winlock": False, "rate": 0})
        b.write_keys(kb, {"swap": False, "nkro": True, "winlock": True, "rate": 3})
        want = bytearray(before); want[0x15], want[0x16] = 1, 3
        self.assertEqual(f.mem, want)
        n = len(f.log); b.write_keys(kb, b.read_keys(kb)); self.assertNotIn(6, f.log[n:])

    def test_active_profile(self):
        kb, f = self.kb(profile=2); b.write_keys(kb, {"winlock": True}); self.assertEqual((f.mem[0x15], f.mem[0x95]), (0, 1))

    def test_clock(self):
        # the bytes the keyboard held from the factory: Saturday 13 Dec 2025, 04:54:54
        self.assertEqual(b.clock_bytes(datetime.datetime(2025, 12, 13, 4, 54, 54)).hex(), "54540406131225")
        self.assertEqual(b.clock_bytes(datetime.datetime(2026, 12, 27, 0, 0, 9))[3], 0)
        kb, f = self.kb(); before = bytes(f.mem); b.sync_clock(kb)
        self.assertEqual(f.mem[:0x23] + f.mem[0x2A:], before[:0x23] + before[0x2A:])

    def test_battery(self):
        kb, _ = self.kb()
        for reply, want in ((b"\x64\x01\0\0\0\0", (100, True)), (b"\x2a\0\0\0\0\0", (42, False)), (b"\xc8\0\0\0\0\0", None)):
            with mock.patch.object(b.scr, "query", return_value=reply): self.assertEqual(b.battery(kb), want)
        with mock.patch.object(b.scr, "query", side_effect=k.KbError("no reply")): self.assertIsNone(b.battery(kb))

    def test_unknown_offsets_refused(self):
        kb, f = self.kb()
        for bad in ({0x30: b"\0"}, {b.RATE: b"\4"}, {b.SWAP: b"\0\0"}):
            with self.assertRaises(k.KbError): b.write(kb, 0, bad)
        self.assertEqual(f.log, [])

    def test_texts_match_in_both_languages(self):
        holes = lambda s: sum(1 for x in string.Formatter().parse(s) if x[1] is not None)
        for key, (en, ar) in {**i.T, **i.MODES}.items():
            self.assertTrue(en and ar, key); self.assertEqual(holes(en), holes(ar), key)
        self.assertEqual(list(i.MODES), list(k.MODES))


if __name__ == "__main__":
    unittest.main()
