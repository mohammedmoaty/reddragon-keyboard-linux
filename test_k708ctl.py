# Copyright © 2026 Mo3ty. All rights reserved.
"""Runs against a simulated keyboard; never touches real hardware."""
import json, os, socket, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace as NS
import k708ctl as k


class FakeKb(threading.Thread):
    def __init__(self, sock, profile=0, status=0, silent=False, ignore_writes=False):
        super().__init__(daemon=True)
        self.s, self.status, self.silent, self.ignore = sock, status, silent, ignore_writes
        self.mem = bytearray(0xC1); self.mem[0] = profile
        for p in range(3):
            self.mem[p*64+1:p*64+9] = bytes([6, 4, 3, 0, 0, 1, 2, 3])
        self.log, self.open = [], False

    def run(self):
        while True:
            try: q = self.s.recv(64)
            except OSError: return
            if not q: return
            assert len(q) == 64 and q[0] == 4
            assert int.from_bytes(q[1:3], "little") == sum(q[3:]) & 0xFFFF
            cmd, n, off = q[3], q[4], int.from_bytes(q[5:7], "little")
            self.log.append(cmd)
            if self.silent: continue
            r = bytearray(q); r[7] = self.status
            if cmd == 1: self.open = True
            if cmd == 2: self.open = False
            if cmd == 5: r[8:8+n] = self.mem[off:off+n]
            if cmd == 6:
                assert self.open
                if not self.ignore: self.mem[off:off+n] = q[8:8+n]
            self.s.send(bytes([1]) + bytes(20))     # a key press arriving in between
            self.s.send(bytes(r))


class T(unittest.TestCase):
    def kb(self, **kw):
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(a.close); self.addCleanup(b.close)
        f = FakeKb(b, **kw); f.start(); self.sock = a
        return k.Keyboard(a.fileno(), timeout=0.3), f

    def test_packet(self):
        p = k.packet(k.READ, 0x141, 8)
        self.assertEqual(p[:8].hex(), "044f000508410100")
        for c in (0x04, 0x07, 0x09, 0x1C, 0xAA):
            with self.assertRaises(k.KbError): k.packet(c)

    def test_write_touches_only_light_bytes_of_active_profile(self):
        kb, f = self.kb(profile=1); before = bytes(f.mem)
        new = k.apply(kb.light(kb.profile()), NS(mode="breathing", brightness=2, speed=5, direction=None, color=b"\xff\0\0", random=False))
        kb.write_light(1, new)
        self.assertEqual(f.mem[65:73].hex(), "02020000" + "00ff0000")
        self.assertEqual(f.mem[:65] + f.mem[73:], before[:65] + before[73:])
        self.assertEqual(f.log[-4:], [1, 6, 2, 5])

    def test_failures(self):
        with self.assertRaisesRegex(k.KbError, "no reply"): self.kb(silent=True)[0].profile()
        with self.assertRaisesRegex(k.KbError, "rejected"): self.kb(status=0xFF)[0].profile()
        with self.assertRaisesRegex(k.KbError, "profile"): self.kb(profile=9)[0].profile()
        with self.assertRaisesRegex(k.KbError, "verification"):
            self.kb(ignore_writes=True)[0].write_light(0, bytes([5, 1, 1, 0, 0, 0, 0, 0]))

    def test_bad_settings_never_sent(self):
        kb, f = self.kb()
        for bad in (b"", bytes(8), bytes([6, 9, 0, 0, 0, 0, 0, 0]), bytes([21, 0, 0, 0, 0, 0, 0, 0])):
            with self.assertRaises(k.KbError): kb.write_light(0, bad)
        self.assertEqual(f.log, [])

    def test_restores_settings_seen_on_real_keyboard(self):
        kb, f = self.kb(); d = bytes.fromhex("010504000000ffff")
        kb.write_light(0, d); self.assertEqual(f.mem[1:9], d)

    def test_restore_accepts_whatever_the_keyboard_had(self):
        kb, f = self.kb(); d = bytes.fromhex("0a050503ffffffff")
        with self.assertRaises(k.KbError): kb.write_light(0, d)
        kb.write_light(0, d, trusted=True); self.assertEqual(f.mem[1:9], d)

    def test_backup_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "b.json"; d = bytes([6, 4, 3, 0, 0, 1, 2, 3])
            k.save(f, 2, d); self.assertEqual(k.load(f), (2, d))
            with self.assertRaises(FileExistsError): k.save(f, 0, d)


if __name__ == "__main__":
    unittest.main()
