#
# Copyright (c) 2026 Simon Peter
#
# SPDX-License-Identifier: BSD-2-Clause
#
"""Offline tests: run with python3 -m unittest. No dongle is touched."""

import importlib.machinery
import importlib.util
import os
import unittest

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ms21xx-edid')
_loader = importlib.machinery.SourceFileLoader('ms21xx_edid', _path)
_spec = importlib.util.spec_from_loader('ms21xx_edid', _loader)
m = importlib.util.module_from_spec(_spec)
_loader.exec_module(m)

TAIL_720 = bytes.fromhex('0f484200001e')


def edid(preferred='720p'):
    base = bytearray(128)
    base[0:8] = m.EDID_HEADER
    base[54:66] = m.MODES[preferred][0]
    base[66:72] = TAIL_720
    base[126] = 1
    base[127] = -sum(base[:127]) & 0xff
    ext = bytearray(128)
    svds = [2, 17, 19, 4 | 0x80, 31, 16, 3]
    ext[0:4] = bytes([2, 3, 4 + 1 + len(svds), 0xf1])
    ext[4] = (2 << 5) | len(svds)
    ext[5:5 + len(svds)] = bytes(svds)
    ext[127] = -sum(ext[:127]) & 0xff
    return bytes(base + ext)


MS2130_EDID_AT = 0x5000


def synthetic_ms2130(preferred='720p', padding=4096):
    """A made-up but structurally valid MS2130 flash image (no vendor code),
    followed by erased flash as a full flash dump would be."""
    code_len = 0xa000
    img = bytearray(0x30 + code_len + 4 + padding)
    img[0:4] = m.MAGIC_MS2130 + code_len.to_bytes(2, 'big')
    img[4:0x30] = bytes(range(4, 0x30))
    img[0x30:0x30 + code_len] = bytes((i * 7) & 0xff for i in range(code_len))
    img[MS2130_EDID_AT:MS2130_EDID_AT + 256] = edid(preferred)
    t = 0x30 + code_len
    img[t:t + 2] = m.be16(sum(img[2:0x0c]) + sum(img[0x10:0x30]))
    img[t + 2:t + 4] = m.be16(sum(img[0x30:t]))
    img[t + 4:] = b'\xff' * padding
    return bytes(img)


def synthetic_image(preferred='720p'):
    """A made-up but structurally valid MS2109 image (no vendor code)."""
    img = bytearray(b'\xff' * m.EEPROM_SIZE)
    code_len = 0x6c7
    img[0:4] = b'\xa5\x5a' + code_len.to_bytes(2, 'big')
    img[4:0x30] = bytes(range(4, 0x30))
    img[0x30:0x30 + code_len] = bytes((i * 7) & 0xff for i in range(code_len))
    e = m.EDID_OFFSET
    img[e:e + 256] = edid(preferred)
    t = 0x30 + code_len
    img[t:t + 2] = m.be16(sum(img[2:0x30]))
    img[t + 2:t + 4] = m.be16(sum(img[0x30:t]))
    return bytes(img)


class Tests(unittest.TestCase):
    def test_synthetic_is_valid(self):
        m.validate(synthetic_image())

    def test_roundtrip_is_exact(self):
        orig = synthetic_image()
        hd = m.set_mode(orig, '1080p')
        self.assertIn('1920x1080', m.describe(hd))
        self.assertIn('native VIC [16]', m.describe(hd))
        self.assertEqual(m.set_mode(hd, '720p'), orig)

    def test_only_edid_bytes_change(self):
        orig = synthetic_image()
        hd = m.set_mode(orig, '1080p')
        e, t = m.EDID_OFFSET, m.trailer_offset(orig)
        for k in range(len(orig)):
            if orig[k] != hd[k]:
                self.assertTrue(e <= k < e + 256 or t <= k < t + 4, hex(k))

    def test_same_mode_is_identity(self):
        orig = synthetic_image()
        self.assertEqual(m.set_mode(orig, '720p'), orig)

    def refused(self, img):
        with self.assertRaises(m.Refused):
            m.set_mode(bytes(img), '1080p')

    def test_refuses_wrong_size(self):
        self.refused(synthetic_image()[:1024])

    def test_refuses_wrong_magic(self):
        img = bytearray(synthetic_image())
        img[0] = 0x96
        self.refused(img)

    def test_refuses_damaged_code(self):
        img = bytearray(synthetic_image())
        img[0x100] ^= 1
        self.refused(img)

    def test_refuses_damaged_edid(self):
        img = bytearray(synthetic_image())
        img[m.EDID_OFFSET + 60] ^= 1
        t = m.trailer_offset(img)
        img[t + 2:t + 4] = m.be16(sum(img[0x30:t]))
        self.refused(img)

    def test_refuses_wrapped_eeprom(self):
        img = synthetic_image()
        self.refused(img[:1024] * 2)

    def test_refuses_missing_vic(self):
        img = bytearray(synthetic_image())
        x = m.EDID_OFFSET + 128
        j = img.index(16, x + 5, x + 12)
        img[j] = 5
        img[x + 127] = -sum(img[x:x + 127]) & 0xff
        t = m.trailer_offset(img)
        img[t + 2:t + 4] = m.be16(sum(img[0x30:t]))
        self.refused(img)

    def test_refuses_blank(self):
        self.refused(b'\xff' * m.EEPROM_SIZE)


class MS2130Tests(unittest.TestCase):
    """Offline only: the MS2130 has not been tested on hardware."""

    def test_synthetic_is_valid(self):
        m.validate(synthetic_ms2130())
        self.assertIn('MS2130', m.describe(synthetic_ms2130()))

    def test_roundtrip_is_exact(self):
        orig = synthetic_ms2130()
        hd = m.set_mode(orig, '1080p')
        self.assertIn('1920x1080', m.describe(hd))
        self.assertEqual(m.set_mode(hd, '720p'), orig)

    def test_only_edid_and_code_checksum_change(self):
        orig = synthetic_ms2130()
        hd = m.set_mode(orig, '1080p')
        t = m.trailer_offset(orig)
        changed = [k for k in range(len(orig)) if orig[k] != hd[k]]
        self.assertTrue(changed)
        for k in changed:
            self.assertTrue(MS2130_EDID_AT <= k < MS2130_EDID_AT + 256 or t + 2 <= k < t + 4, hex(k))

    def test_version_bytes_outside_header_sum(self):
        img = bytearray(synthetic_ms2130())
        img[0x0c:0x10] = b'\x20\x23\x04\x22'
        m.validate(bytes(img))

    def refused(self, img):
        with self.assertRaises(m.Refused):
            m.set_mode(bytes(img), '1080p')

    def test_refuses_damaged_header(self):
        img = bytearray(synthetic_ms2130())
        img[0x08] ^= 1
        self.refused(img)

    def test_refuses_damaged_code(self):
        img = bytearray(synthetic_ms2130())
        img[0x100] ^= 1
        self.refused(img)

    def test_refuses_two_edids(self):
        img = bytearray(synthetic_ms2130())
        img[0x7000:0x7100] = edid()
        t = m.trailer_offset(img)
        img[t + 2:t + 4] = m.be16(sum(img[0x30:t]))
        self.refused(img)

    def test_refuses_truncated(self):
        self.refused(synthetic_ms2130(padding=0)[:-2])

    def test_refuses_eeprom_variant(self):
        img = bytearray(synthetic_ms2130())
        img[0:2] = b'\x5a\xa5'
        self.refused(img)

    def test_dongle_commands_refuse_ms2130(self):
        with self.assertRaises(m.Refused):
            m.require_ms2109(synthetic_ms2130())

    @unittest.skipUnless(os.environ.get('MS2130_IMAGES'),
                         'set MS2130_IMAGES to a directory of real MS2130 firmware images')
    def test_real_images(self):
        d = os.environ['MS2130_IMAGES']
        names = sorted(n for n in os.listdir(d) if n.endswith('.bin'))
        self.assertTrue(names)
        for n in names:
            with open(os.path.join(d, n), 'rb') as f:
                orig = f.read()
            m.validate(orig)
            for mode, size in (('1080p', '1920x1080'), ('720p', '1280x720')):
                new = m.set_mode(orig, mode)
                self.assertIn(size, m.describe(new), n)
                self.assertEqual(len(new), len(orig), n)


if __name__ == '__main__':
    unittest.main()
