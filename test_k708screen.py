# Copyright © 2026 Mo3ty. All rights reserved.
"""Screen upload against a simulated keyboard; never touches real hardware."""
import socket, tempfile, threading, unittest
from pathlib import Path
from PIL import Image
import k708ctl as k, k708screen as s

CAPS = bytearray(37); CAPS[:2] = b"\xaa\x55"; CAPS[31:33] = bytes([240, 135]); CAPS[35] = 0x55


class FakeScreen(threading.Thread):
    def __init__(self, sock, fail_at=None):
        super().__init__(daemon=True)
        self.s, self.fail_at, self.log, self.flash = sock, fail_at, [], None
        self.mem = bytearray(0xC0); self.mem[0:49] = bytes(range(49))
        self.default = bytearray(b"\x20\0\0" * 128)   # a few real codes: Esc, A, S, Caps, Fn
        for i, c in ((0, "200029"), (49, "200004"), (50, "200016"), (48, "200039"), (89, "a00100")): self.default[i*3:i*3+3] = bytes.fromhex(c)
        self.maps = self.default * 3; self.macros = bytearray(3072); self.live = bytearray(384)
        self.colors = bytearray(b"\x83\x6b\x83" * 128 + b"\x55" * 128)
        self.mem[0] = 0; self.mem[0x21:0x23] = b"\0\1"; self.mem[0x2B:0x2D] = b"\x64\0"

    def run(self):
        while True:
            try: q = self.s.recv(64)
            except OSError: return
            if not q: return
            assert len(q) == 64 and int.from_bytes(q[1:3], "little") == sum(q[3:]) & 0xFFFF
            cmd, n, off = q[3], q[4], int.from_bytes(q[5:7], "little")
            if cmd != 0x21 or self.log[-1:] != [0x21]: self.log.append(cmd)
            r = bytearray(q)
            if cmd == 3: r[8:45] = CAPS
            if cmd == 5: r[8:8+n] = self.mem[off:off+n]
            if cmd == 6: self.mem[off:off+n] = q[8:8+n]
            if cmd == 0x0A: r[8:8+n] = self.colors[off:off+n]
            for c, m in ((7, self.default), (8, self.maps), (0x14, self.macros)):
                if cmd == c: r[8:8+n] = m[off:off+n]
            for c, m in ((9, self.maps), (0x12, self.live), (0x15, self.macros)):
                if cmd == c: m[off:off+n] = q[8:8+n]
            if cmd == 0x0B: self.colors[off:off+n] = q[8:8+n]
            if cmd == 0x23: self.flash = bytearray()
            if cmd == 0x21:
                off = int.from_bytes(q[5:8], "little")
                if off == self.fail_at: r[7] = 0xFF
                else:
                    assert off == len(self.flash); self.flash += q[8:8+n]
            self.s.send(bytes([1]) + bytes(20)); self.s.send(bytes(r))


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.dir = Path(self.t.name); old = k.BACKUP_DIR; k.BACKUP_DIR = self.dir
        self.addCleanup(setattr, k, "BACKUP_DIR", old)

    def kb(self, **kw):
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(a.close); self.addCleanup(b.close); self.sock = a
        f = FakeScreen(b, **kw); f.start(); return k.Keyboard(a.fileno()), f

    def test_colours(self):
        S = s.Screen(240, 135, 50)
        for c, want in (("#ff0000", "f800"), ("#00ff00", "07e0"), ("#0000ff", "001f"), ("#ffffff", "ffff"), ("#123456", "11aa")):
            e = s.encode(Image.new("RGB", (240, 135), c), S)
            self.assertEqual((len(e), e[:2].hex(), e[64798:64800].hex(), e[64800:].count(0)), (65536, want, want, 736))

    def test_picture(self):
        kb, f = self.kb(); before = bytes(f.mem)
        im = Image.new("RGB", (240, 135), "red"); im.putpixel((1, 0), (0, 0, 255))
        s.upload(kb, [im])
        self.assertEqual((len(f.flash), f.flash[:6].hex()), (65536, "f800001ff800"))
        self.assertEqual(f.log, [3, 5, 5, 1, 1, 6, 6, 2, 5, 5, 0x23, 0x21, 2])
        want = bytearray(before); want[0x21:0x23] = b"\1\1"
        self.assertEqual(f.mem, want)                       # clock and lighting untouched
        s.restore_original(kb); self.assertEqual(f.mem, before)

    def test_animation_crosses_16_bit_offsets(self):
        kb, f = self.kb(); p = self.dir / "a.gif"
        cs = ["red", "lime", "blue"]
        fr = [Image.new("RGB", (300, 300), c) for c in cs]
        fr[0].save(p, save_all=True, append_images=fr[1:], duration=80)
        frames, ms = s.load_frames(p, s.screen(kb)); s.upload(kb, frames, ms)
        self.assertEqual([f.flash[i * 65536:i * 65536 + 2].hex() for i in range(3)], ["f800", "07e0", "001f"])
        self.assertEqual((f.mem[0x21:0x23], f.mem[0x2B:0x2D]), (b"\2\3", b"\x50\0"))

    def test_long_gif_is_thinned_and_keeps_its_length(self):
        p = self.dir / "l.gif"; fr = [Image.new("RGB", (20, 20), (i, 255 - i, 0)) for i in range(0, 200, 2)]
        fr[0].save(p, save_all=True, append_images=fr[1:], duration=50)
        frames, ms = s.load_frames(p, s.Screen(240, 135, 50))
        self.assertEqual((len(frames), ms), (50, 100))

    def test_failure_ends_session(self):
        kb, f = self.kb(fail_at=560)
        with self.assertRaisesRegex(k.KbError, "rejected"): s.upload(kb, [Image.new("RGB", (240, 135))])
        self.assertEqual(f.log[-1], 2)

    def test_limits(self):
        kb, f = self.kb()
        for bad in ([], [Image.new("RGB", (240, 135))] * 51, [Image.new("RGB", (10, 10))]):
            with self.assertRaises(k.KbError): s.upload(kb, bad)
        self.assertNotIn(0x23, f.log)
        with self.assertRaises(k.KbError): s.raw_packet(0x1C)

    def test_fits(self):
        for fit in ("cover", "contain", "stretch"):
            self.assertEqual(s.fit_image(Image.new("RGBA", (77, 500), (255, 0, 0, 0)), (240, 135), fit).size, (240, 135))


    def test_copy_of_what_is_on_the_keyboard(self):
        kb, f = self.kb(); z = s.Screen(240, 135, 50)
        self.assertIsNone(s.current(kb, z))
        frames = [Image.effect_noise((240, 135), 90).convert("RGB")] * 2 + [Image.new("RGB", (240, 135), "red")]
        s.upload(kb, frames, 180); got, ms = s.current(kb, z)
        self.assertEqual(([x.tobytes() for x in got], ms), ([x.tobytes() for x in frames], 180))
        f.mem[0x22] = 9; self.assertIsNone(s.current(kb, z)); f.mem[0x22] = 3       # changed by another program
        f.fail_at = 112
        with self.assertRaises(k.KbError): s.upload(kb, frames[:1], 100)
        self.assertIsNone(s.current(kb, z))


if __name__ == "__main__":
    unittest.main()
