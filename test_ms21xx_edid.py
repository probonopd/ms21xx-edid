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


def synthetic_image(preferred='720p'):
    """A made-up but structurally valid MS2109 image (no vendor code)."""
    img = bytearray(b'\xff' * m.EEPROM_SIZE)
    code_len = 0x6c7
    img[0:4] = b'\xa5\x5a' + code_len.to_bytes(2, 'big')
    img[4:0x30] = bytes(range(4, 0x30))
    img[0x30:0x30 + code_len] = bytes((i * 7) & 0xff for i in range(code_len))
    e = m.EDID_OFFSET
    base = bytearray(128)
    base[0:8] = bytes.fromhex('00ffffffffffff00')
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
    img[e:e + 128] = base
    img[e + 128:e + 256] = ext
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


if __name__ == '__main__':
    unittest.main()
