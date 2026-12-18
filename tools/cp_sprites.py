#!/usr/bin/env python3
"""Build COPS dashboard tiles, palettes and alternative OBJ layouts."""

from pathlib import Path
import struct
import sys


# Palette entry zero is transparent. The reticle swaps only palette bits.
COLORS = (
    0x000000, 0x091527, 0x10283F, 0x22465B,
    0x486E82, 0x5CE5FF, 0x129FCE, 0xF7FDFF,
    0xA5BDD0, 0xFFDB5F, 0xF69339, 0xFF6263,
    0xAB3451, 0x60FBA5, 0x11A474, 0x020710,
)

# Five columns, most significant bit at the left.
GLYPHS = {
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14),
    '2': (14, 17, 1, 2, 4, 8, 31), '3': (30, 1, 1, 14, 1, 1, 30),
    '4': (2, 6, 10, 18, 31, 2, 2), '5': (31, 16, 16, 30, 1, 1, 30),
    '6': (14, 16, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14), '9': (14, 17, 17, 15, 1, 1, 14),
    'A': (14, 17, 17, 31, 17, 17, 17), 'C': (15, 16, 16, 16, 16, 16, 15),
    'D': (30, 17, 17, 17, 17, 17, 30), 'E': (31, 16, 16, 30, 16, 16, 31),
    'F': (30, 16, 16, 28, 16, 16, 16), 'J': (7, 2, 2, 2, 2, 18, 12),
    'H': (17, 17, 17, 31, 17, 17, 17), 'I': (14, 4, 4, 4, 4, 4, 14),
    'L': (16, 16, 16, 16, 16, 16, 31), 'M': (17, 27, 21, 21, 17, 17, 17),
    'N': (17, 25, 25, 21, 19, 19, 17), 'V': (17, 17, 17, 17, 17, 10, 4),
    'O': (14, 17, 17, 17, 17, 17, 14), 'P': (30, 17, 17, 30, 16, 16, 16),
    'R': (30, 17, 17, 30, 20, 18, 17), 'S': (15, 16, 16, 14, 1, 1, 30),
    'T': (31, 4, 4, 4, 4, 4, 4), 'U': (17, 17, 17, 17, 17, 17, 14),
    'G': (15, 16, 16, 23, 17, 17, 15), 'W': (17, 17, 17, 21, 21, 21, 10),
    'Y': (17, 17, 10, 4, 4, 4, 4),
}


def lettering(word, width, color, background=0):
    pixels = [[background] * width for _ in range(8)]
    start = (width - (6 * len(word) - 1)) // 2
    assert start >= 0
    shade = {5: 6, 7: 8, 8: 4, 9: 10, 11: 12, 13: 14}[color]
    for pos, letter in enumerate(word):
        left = start + 6 * pos
        for y, row in enumerate(GLYPHS[letter]):
            for x in range(5):
                if row & (16 >> x):
                    pixels[y][left + x] = color if y < 6 else shade
    return pixels


def reticle(calibrating=False):
    pixels = [[0] * 16 for _ in range(16)]
    # A hollow ring, a single pixel at the exact hit-test coordinate, and
    # black key lines keep the pointer legible over dark or very bright video.
    for y in range(-7, 8):
        for x in range(-7, 8):
            radius = x*x + y*y
            end = min(abs(x), abs(y))
            axis = max(abs(x), abs(y))
            ink = 0
            if calibrating:
                if radius <= 43:
                    ink = 7 if radius > 14 else 15
            else:
                if 16 <= radius <= 39 or (end <= 1 and axis >= 3):
                    ink = 15
                if 22 <= radius <= 30:
                    ink = 5
                if end == 0 and axis >= 3:
                    ink = 7
                if axis == 1:
                    ink = 15
            pixels[7 + y][7 + x] = ink
    pixels[7][7] = 9
    return pixels


def bitplanes(tile):
    return bytes(sum(((color >> bit) & 1) << (7-x) for x, color in enumerate(row))
                 for pair in (0, 2) for row in tile for bit in (pair, pair+1))


def palette_data():
    out = bytearray()
    for bright, shade in ((5, 6), (13, 14), (9, 10), (11, 12)):
        palette = list(COLORS)
        palette[5], palette[6] = COLORS[bright], COLORS[shade]
        for rgb in palette:
            color = sum(((rgb >> (16 - 8*c)) & 255) * 31 // 255 << (5*c) for c in range(3))
            out.extend(struct.pack('<H', color))
    return bytes(out)


def build(folder):
    directory = Path(folder)
    directory.mkdir(parents=True, exist_ok=True)
    ids = {}
    tiles = [bytes(32) for _ in range(32)]

    # The PPU addresses the bottom row of a 16x16 object at tile number +16.

    for index, image in ((0, reticle()), (4, reticle(True))):
        for y in (0, 8):
            for x in (0, 8):
                tile = [row[x:x+8] for row in image[y:y+8]]
                tiles[index + x//8 + 2*y] = bitplanes(tile)

    # Each tile is eight rows of eight palette indices.
    def add(name, image):
        assert len(image) == 8 and all(len(row) == len(image[0]) for row in image)
        assert len(image[0]) % 8 == 0
        ids[name] = len(tiles)
        for left in range(0, len(image[0]), 8):
            tiles.append(bitplanes([row[left:left+8] for row in image]))

    def art(name, *rows):
        add(name, [[int(c, 16) for c in row] for row in rows])

    art("CORNER", "11111110", "15555551", "15111110", "15100000",
        "15100000", "15100000", "15100000", "01000000")
    for i in range(10):
        add('DIGIT' + str(i), lettering(str(i), 8, 7))
    # Dark blue backplates with red/blue lights at the outer edges.
    def panel(name, text, width, color=7, light=None):
        plate = lettering(text, width, color, 1)
        for i, row in enumerate(plate):
            row[0] = row[-1] = 0
            row[1] = row[-2] = 0 if i in (0, 7) else 3
            if light:
                ink = (1, light+1, 7, light, light, light+1, 1, 1)[i]
                row[4:7] = row[-7:-4] = [ink]*3
        add(name, plate)

    panel('PTS', 'SCORE', 48, light=11)
    panel('VEST', 'VEST', 48, light=5)
    panel('MAGAZINE', 'AMMO', 64, 9, light=9)
    for name in ('PAD', 'MOUSE', 'SCOPE', 'JUSTIFIER'):
        panel(name, name, 64, 5)
    for name, color in (('WATCH', 8), ('FIRE', 9), ('HIT', 13), ('MISS', 11),
                        ('RELOAD', 5), ('DAMAGE', 11), ('EMPTY', 11), ('AIM', 9)):
        add(name, lettering(name, 64, color))
    for name, color in (('FUEL', 7), ('STEER', 5), ('READY', 8), ('CRASH', 11)):
        panel(name, name, 40, color)
    panel('PAUSED', 'PAUSED', 48, 9)

    # The lit vest lamps echo the red lenses on the cabinet. Empty lamps
    # and spent rounds retain their outlines so the capacity stays visible.
    for name, rows, colors in (
        ('LAMP', ('00111100', '01233210', '12332221', '13222221',
                  '12222221', '12222221', '01222210', '00111100'), (12, 11, 7)),
        ('ROUND', ('00022000', '00232200', '00232100', '01222210',
                   '02322210', '02322210', '01111110', '02222220'), (10, 9, 7)),
    ):
        for suffix, inks in (('_OFF', (3, 2, 4)), ('_ON', colors)):
            add(name + suffix, [[(0, *inks)[int(ch)] for ch in row] for row in rows])

    # The gold triangle points down at the target. The blue triangle points
    # up at the player. Their footprints never mask each other when aligned.
    art('DOWN', '79999990', '0a999a00', '00a9a000', '00090000',
        '00000000', '00000000', '00000000', '00000000')
    art('UP', '00000000', '00000000', '00000000', '00000000',
        '00050000', '00555000', '05575500', '55577550')
    art('RAIL', '00000000', '00000000', '00000000', '83333333',
        '43333333', '00000000', '00000000', '00000000')
    art('TANK_OFF', '00000000', '33333330', '32222230', '32222230',
        '32222230', '32222230', '33333330', '00000000')
    art('TANK_ON', '00000000', '66666660', '57777750', '55555550',
        '55555550', '65555560', '66666660', '00000000')

    # The first two 16x16 OBJs alias the pointer with opposite high X bits.
    # All mode-specific objects are 8x8 so the high table stays static.
    high = bytearray(32)
    oam = bytearray()

    def group(name, x, y, tile, count, step=8, sequential=False, large=False, negative=False):
        ids[name] = len(oam)
        for i in range(count):
            idx = len(oam) // 4
            high[idx // 4] |= (large * 2 + negative) << (2 * (idx % 4))
            oam.extend((x + i*step, y, tile + i*sequential, 0x30))

    group('CURSOR', 0, 239, 0, 1, large=True)
    group('EDGE', 0, 239, 0, 1, large=True, negative=True)
    group('PAUSE', 104, 239, ids['PAUSED'], 6, sequential=True)
    group('GUIDE', 0, 239, ids['CORNER'], 4)
    prefix = bytes(oam)
    ids['DASH'] = len(prefix)
    # NTSC video starts at y=26. Leave two black rows under the panel.
    top, bottom = 6, 16
    group('SCORE', 12, bottom, ids['DIGIT0'], 5)
    group('LIVES', 206, bottom, ids['LAMP_OFF'], 3, 14)
    group('SCORE_CAPTION', 8, top, ids['PTS'], 6, sequential=True)
    group('VEST_CAPTION', 200, top, ids['VEST'], 6, sequential=True)
    common = bytes(oam)

    group('TARGET', 106, bottom, ids['DOWN'], 1)
    group('WHEEL', 106, bottom, ids['UP'], 1)
    group('TRACK', 106, bottom, ids['RAIL'], 10)
    group('DIRECTION', 62, bottom, ids['READY'], 5, sequential=True)
    group('FUEL_CAPTION', 62, top, ids['FUEL'], 5, sequential=True)
    group('FUEL_BAR', 106, top, ids['TANK_OFF'], 10)
    driving = bytes(oam)
    ids['SIZE'] = len(driving)

    oam = bytearray(common)
    group('AMMO', 66, bottom, ids['ROUND_OFF'], 6, 10)
    group('AMMO_CAPTION', 62, top, ids['MAGAZINE'], 8, sequential=True)
    group('DEVICE', 130, top, ids['PAD'], 8, sequential=True)
    group('STATUS', 130, bottom, ids['WATCH'], 8, sequential=True)
    shooting = bytes(oam)
    assert len(tiles) <= 256 and len(shooting) <= ids['SIZE'] <= 256
    # Allow for a cursor and up to four guide corners at the very top.
    for template in (shooting, driving):
        for y in range(26):
            count = sum(row <= y < row + 8 for row in template[1::4])
            assert count <= (26 if y >= 18 else 32)
    hidden = bytes((0, 239, 0, 0))
    # A centered scoreboard at mission end. No stale driving prompts.
    result = bytearray(prefix)
    for idx in range(5):
        result.extend((108+idx*8, bottom, ids['DIGIT0'], 0x30))
    result.extend(hidden*3)
    for idx in range(6):
        result.extend((104+idx*8, top, ids['PTS']+idx, 0x30))
    for name, template in (('drive', driving), ('shoot', shooting), ('result', result)):
        data = template[len(prefix):] + hidden * ((ids['SIZE'] - len(template)) // 4)
        (directory / (name + '.bin')).write_bytes(data)
    oam = prefix + hidden * ((512 - len(prefix)) // 4)
    (directory / 'tiles.bin').write_bytes(b''.join(tiles))
    (directory / 'palette.bin').write_bytes(palette_data())
    (directory / 'oam.bin').write_bytes(oam + high)
    (directory / 'layout.inc').write_text(''.join(
        f'.def CPUI.{name} {value}\n' for name, value in ids.items()), encoding='ascii')


if __name__ == '__main__':
    build(sys.argv[1])
