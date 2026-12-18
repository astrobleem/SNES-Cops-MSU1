"""COPS cabinet screens. Rasterize directly on the 256x160 SNES pixel grid."""
import struct

from PIL import Image, ImageDraw


def _rgb(r, g, b):
    return tuple(round(c * 255 / 31) for c in (r, g, b))


# A single 4bpp palette with room for the transparent entry.
_PALETTE = tuple(
    _rgb(*c) for c in (
        (0, 0, 1), (1, 2, 5), (2, 5, 10), (5, 10, 16), (15, 20, 24),
        (1, 7, 30), (3, 21, 31), (17, 28, 31), (31, 31, 31),
        (13, 1, 5), (30, 2, 5), (31, 15, 14),
        (29, 13, 1), (31, 25, 5), (31, 30, 19),
    )
)

INK, NIGHT, NAVY, STEEL, SILVER, BLUE, CYAN, ICE, WHITE, WINE, RED, PINK, ORANGE, GOLD, CREAM = _PALETTE

# Seven rows, high bit on the left. Fixed advances keep the help page aligned.
_FONT = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30),
    'C': (15, 16, 16, 16, 16, 16, 15), 'D': (30, 17, 17, 17, 17, 17, 30),
    'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (15, 16, 16, 23, 17, 17, 15), 'H': (17, 17, 17, 31, 17, 17, 17),
    'I': (31, 4, 4, 4, 4, 4, 31), 'J': (7, 2, 2, 2, 2, 18, 12),
    'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 25, 25, 21, 19, 19, 17),
    'O': (14, 17, 17, 17, 17, 17, 14), 'P': (30, 17, 17, 30, 16, 16, 16),
    'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30), 'T': (31, 4, 4, 4, 4, 4, 4),
    'U': (17, 17, 17, 17, 17, 17, 14), 'V': (17, 17, 17, 17, 17, 10, 4),
    'W': (17, 17, 17, 21, 21, 27, 17), 'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4), 'Z': (31, 1, 2, 4, 8, 16, 31),
    '-': (0, 0, 0, 31, 0, 0, 0), '/': (1, 1, 2, 4, 8, 16, 16),
    ' ': (0,) * 7,
}


def _text(d, x, y, word, ink, scale=1, center=True):
    if center:
        x -= (len(word) * 6 - 1) * scale // 2
    for c in word:
        for row, mask in enumerate(_FONT[c]):
            for col in range(5):
                if mask & (16 >> col):
                    a, b = x + col * scale, y + row * scale
                    d.rectangle((a, b, a + scale - 1, b + scale - 1), ink)
        x += 6 * scale


def _skyline(d):
    # Repeating steel windows and the towers on either side of the marquee.
    d.rectangle((0, 0, 255, 45), NIGHT)
    for i in range(16):
        x, top = 16 * i, (19, 9, 14, 23, 13, 22, 14, 18,
                           25, 15, 12, 23, 16, 10, 19, 15)[i]
        if i in (1, 4, 13):
            d.rectangle((x + 4, top - 3, x + 10, top), NAVY)
            d.line((x + 7, top - 7, x + 7, top), STEEL)
            d.point((x + 7, top - 7), RED)
        d.rectangle((x, top, x + 14, 45), NAVY)
        d.line((x, top, x + 14, top), STEEL)
        for y in range(top + 3, 44, 4):
            for a in range(x + 2, x + 14, 4):
                if (a * 5 + y * 3) % 11 < 7:
                    d.line((a, y, a + 1, y), STEEL if (a + y) % 5 else SILVER)


def _logo(d):
    # The sign is four 26-pixel stencils. Cut the bridge before drawing
    # the bevel so the dark groove remains visible after quantization.
    spans = {
        'C': [(0, 0, 25, 6), (0, 6, 7, 26), (0, 26, 25, 32), (18, 6, 25, 10), (18, 22, 25, 26)],
        'O': [(0, 0, 25, 6), (0, 6, 7, 26), (0, 26, 25, 32), (18, 6, 25, 26)],
        'P': [(0, 0, 25, 6), (0, 6, 7, 32), (7, 14, 25, 20), (18, 6, 25, 14)],
        'S': [(0, 0, 25, 6), (0, 6, 7, 16), (0, 13, 25, 19), (18, 17, 25, 26),
              (0, 26, 25, 32), (18, 6, 25, 9), (0, 23, 7, 26)],
    }
    for i, c in enumerate('COPS'):
        cells = set()
        for x, y, r, b in spans[c]:
            for v in range(y, b + 1):
                for u in range(x, r + 1):
                    bottom = 20 if c == 'P' else 32
                    if 12 <= u <= 13 or min(u, 25 - u) + min(v, abs(bottom - v)) < 4:
                        if c != 'P' or v <= 20 or u >= 12:
                            continue
                    cells.add((u, v))
        x, y = 68 + i * 31, 6
        for dx, dy, color in ((2, 3, INK), (1, 2, BLUE), (0, 1, STEEL)):
            d.point([(x + u + dx, y + v + dy) for u, v in cells], fill=color)
        for u, v in cells:
            color = WHITE if v < 15 else ICE if v < 25 else SILVER
            if (u, v - 1) not in cells:
                color = WHITE
            elif (u + 1, v) not in cells:
                color = CYAN
            d.point((x + u, y + v), color)


def _beacons(d, y):
    # Red and blue lenses with three mirrored reflector cones on each side.
    d.rectangle((0, y - 2, 255, y + 12), INK)
    d.line((0, y - 2, 255, y - 2), STEEL)
    d.line((0, y + 12, 255, y + 12), STEEL)
    for i, (dark, hue, hot) in enumerate(((WINE, RED, PINK), (NAVY, BLUE, CYAN))):
        x = 7 if not i else 145
        for j in range(3):
            a = x + 35 * j
            d.rectangle((a, y, a + 33, y + 9), dark)
            d.rectangle((a + 1, y + 2, a + 32, y + 7), hue)
            d.polygon([(a + 4, y + 1), (a + 29, y + 1), (a + 25, y + 7),
                       (a + 8, y + 7)], hot)
            d.rectangle((a + 10, y + 2, a + 23, y + 4), WHITE)
            d.line((a + 2, y + 8, a + 31, y + 8), hue)
    for yy in range(y, y + 10, 2):
        d.line((116, yy, 139, yy), STEEL)


def _panel(d, x, selected, wheel):
    color, edge, panel = (GOLD, CREAM, NIGHT) if selected else (STEEL, SILVER, NIGHT)
    d.rectangle((x - 55, 74, x + 55, 122), color)
    d.rectangle((x - 53, 76, x + 53, 120), panel)
    d.line((x - 55, 74, x + 55, 74), edge)
    d.rectangle((x - 52, 102, x + 52, 119), color if selected else NAVY)
    if selected:
        for s in (-1, 1):
            d.polygon([(x + s * 46, 84), (x + s * 40, 89),
                       (x + s * 46, 94)], GOLD)
    for i in range(4):
        for s in (-1, 1):
            a = x + s * (22 + 4 * i)
            d.line((a, 86, a - 3, 92), NAVY, 2)
    ring, ink = (WHITE, GOLD) if selected else (ICE, CYAN)
    d.ellipse((x - 11, 78, x + 11, 100), outline=ring, width=2)
    if wheel:
        d.polygon([(x - 9, 87), (x + 9, 87), (x + 9, 90),
                   (x + 4, 91), (x + 2, 98), (x - 2, 98),
                   (x - 4, 91), (x - 9, 90)], ring)
        d.ellipse((x - 4, 85, x + 4, 93), fill=panel, outline=ring)
        d.rectangle((x - 1, 88, x + 1, 90), ink)
    else:
        for s in (-1, 1):
            d.line((x + s * 5, 89, x + s * 14, 89), ink, 2)
            d.line((x, 89 + s * 5, x, 89 + s * 11), ink, 2)
        d.ellipse((x - 2, 87, x + 2, 91), fill=RED)
    _text(d, x, 104, 'DRIVE' if wheel else 'SHOOT', INK if selected else ICE, 2)


def _button(d, x, y, key, action, ink=GOLD):
    w = 6 * len(key) + 5
    d.rectangle((x, y - 2, x + w - 1, y + 8), ink)
    _text(d, x + 3, y, key, INK, center=False)
    _text(d, x + w + 4, y, action, WHITE, center=False)


def _menu(d, index):
    _text(d, 128, 63, 'CHOOSE YOUR FIRST CALL', ICE)
    for sign in (-1, 1):
        x = 50 if sign < 0 else 205
        d.polygon([(x, 63), (x + sign * 4, 66), (x, 69)], ICE)
        d.line((x + sign * 10, 66, x + sign * 37, 66), STEEL)
    _panel(d, 67, not index & 1, True)
    _panel(d, 188, bool(index & 1), False)
    _button(d, 13, 129, 'Y', 'ASSIST ' + ('ON' if index < 2 else 'OFF'), ICE)
    _button(d, 104, 129, 'X', 'MIXED', GOLD)
    _button(d, 175, 129, 'B', 'CONTROLS', ICE)
    d.rectangle((0, 142, 255, 159), NAVY)
    _text(d, 128, 147, 'PRESS START OR A', GOLD)


def _help(d):
    _text(d, 128, 6, 'CONTROLS', WHITE, 2)
    _beacons(d, 25)
    for x, title, items in (
        (12, 'DRIVE', ('LEFT/RIGHT  STEER', 'A OR UP     GAS',
                       'MOUSE X     STEER', 'LEFT CLICK  GAS')),
        (136, 'SHOOT', ('D-PAD     AIM', 'A         FIRE',
                        'B         RELOAD', 'GUN OFFSCREEN', 'TO RELOAD')),
    ):
        _text(d, x, 44, title, GOLD, center=False)
        for i, item in enumerate(items):
            _text(d, x, 56 + i * 11, item, WHITE, center=False)
    d.line((126, 43, 126, 107), STEEL)
    d.rectangle((8, 114, 247, 138), NAVY)
    _text(d, 128, 117, 'START TO PAUSE OR RESUME', ICE)
    _text(d, 128, 128, 'B WHILE PAUSED TO EXIT', WHITE)
    _text(d, 128, 147, 'B TO RETURN', GOLD)


_RESULTS = {
    5: ('OUT OF FUEL', 'KEEP THE GAS DOWN'),
    6: ('CRASH', 'FOLLOW THE STEERING MARKER'),
    7: ('VEST DOWN', 'SHOOT BEFORE THEY FIRE'),
    8: ('COURSE COMPLETE', 'END OF WATCH'),
    9: ('FINAL MISSED', 'END OF WATCH'),
    10: ('AREA CLEAR', 'END OF WATCH'),
}


def _result(d, index):
    heading, tip = _RESULTS[index]
    retry = index in (5, 6, 7)
    color = PINK if retry or index == 9 else ICE
    _text(d, 128, 70, heading, color, 2)
    _text(d, 128, 104, tip, WHITE)
    for y in (94, 121):
        d.line((13, y, 242, y), STEEL)
    if retry:
        _button(d, 21, 138, 'START/A', 'CONTINUE')
        _button(d, 184, 138, 'B', 'MENU', ICE)
    else:
        _button(d, 74, 138, 'START/A', 'MAIN MENU')


def card(index):
    """Return an RGB image for one menu or outcome chapter, numbered 0..10."""
    image = Image.new('RGB', (256, 160), INK)
    d = ImageDraw.Draw(image)
    if index == 4:
        _help(d)
    else:
        _skyline(d)
        _logo(d)
        _beacons(d, 46)
        if index in range(4):
            _menu(d, index)
        else:
            _result(d, index)
    return image


def encode_card(index):
    """Return exact SNES 4bpp patterns, tilemap and palette for one card."""
    image = card(index)
    pixels = image.load()
    # Use palette zero throughout. Transparent entry 0 is never drawn.
    indices = {color: i for i, color in enumerate(_PALETTE, start=1)}
    palette = struct.pack('<16H', 0, *(
        sum((level >> 3) << (5 * n) for n, level in enumerate(color))
        for color in _PALETTE
    ))
    patterns = {}
    tilemap = bytearray()
    for y in range(0, image.height, 8):
        for x in range(0, image.width, 8):
            bits = bytearray(32)
            for row in range(8):
                for col in range(8):
                    ink = indices[pixels[x + col, y + row]]
                    # Interleaved low planes followed by interleaved high planes.
                    for plane, base in enumerate((0, 1, 16, 17)):
                        bits[base + 2 * row] |= ((ink >> plane) & 1) << (7 - col)
            entry = patterns.setdefault(bytes(bits), len(patterns))
            tilemap.extend(struct.pack('<H', entry))
    if len(patterns) > 512:
        raise ValueError(f'Card {index} needs {len(patterns)} tiles, maximum is 512')
    return b''.join(patterns), bytes(tilemap), palette
