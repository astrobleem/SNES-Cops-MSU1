"""Exercise the ROM's tile and palette constraints without arcade media."""
from concurrent.futures import ThreadPoolExecutor
from random import Random
from struct import unpack
from unittest import TestCase, main

if __package__:
    from . import encode_frame, prepare
else:
    from __init__ import encode_frame, prepare


def decode(frame):
    """Read tilemap words, reflections and planar data in SNES order."""
    tiles, tilemap, palette = frame
    colors = unpack('<128H', palette)
    out = bytearray(256 * 160 * 3)
    for i, entry in enumerate(unpack('<640H', tilemap)):
        base = 32 * (entry & 0x3ff)
        for j in range(64):
            y, x = divmod(j, 8)
            if entry & 0x4000:
                x = 7 - x
            if entry & 0x8000:
                y = 7 - y
            index = 0
            for plane, offset in enumerate((0, 1, 16, 17)):
                bit = (tiles[base + offset + 2*y] >> (7 - x)) & 1
                index |= bit << plane
            if index == 0:
                raise AssertionError('Transparent pixel in movie')
            word = colors[16 * ((entry >> 10) & 7) + index]
            dst = 3*((8*(i//32) + j//8)*256 + 8*(i%32) + j%8)
            for k in range(3):
                intensity = (word >> (5*k)) & 31
                out[dst+k] = intensity << 3 | intensity >> 2
    return bytes(out)


class FrameEncoder(TestCase):
    @classmethod
    def setUpClass(cls):
        prepare()

    def test_shape(self):
        for bad in [b'', bytes(256*160*3-1), bytes(256*160*4)]:
            with self.assertRaises(ValueError):
                encode_frame(bad)

    def test_reflections_and_opaque_black(self):
        colors = [b'\x00\x00\x00', b'\xff\x00\x00', b'\x00\xff\x00', b'\x00\x00\xff']
        # Asymmetric, reflected copies of a single tile. Verify bitplanes,
        # RGB order and both map flags through an independent decode.
        def pixel(x, y):
            px = x % 8 if not x & 8 else 7 - x % 8
            py = y % 8 if not y & 8 else 7 - y % 8
            return colors[1 if px == 0 else 2 if py == 6 else 3 if px > py else 0]

        raw = b''.join(pixel(x, y) for y in range(160) for x in range(256))
        frame = encode_frame(raw)
        self.assertEqual(len(frame[0]), 32)
        self.assertEqual({m >> 14 for m in unpack('<640H', frame[1])}, {0, 1, 2, 3})
        self.assertEqual(decode(frame), raw)

    def test_concurrent_high_detail(self):
        raw = Random(321).randbytes(256 * 160 * 3)
        with ThreadPoolExecutor(max_workers=3) as pool:
            one, two, three = pool.map(encode_frame, [raw] * 3)
        self.assertEqual(one, two)
        self.assertEqual(one, three)
        tiles, tilemap, palette = one
        self.assertTrue(32 <= len(tiles) <= 512 * 32)
        self.assertEqual(len(tiles) % 32, 0)
        for entry in unpack('<640H', tilemap):
            self.assertLess(entry & 0x3ff, len(tiles)//32)
            self.assertEqual(entry & 0x2000, 0)
        for index, word in enumerate(unpack('<128H', palette)):
            self.assertLess(word, 32768)
            if index % 16 == 0:
                self.assertEqual(word, 0)
        decode(one)


if __name__ == '__main__':
    main()
