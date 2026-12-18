"""Create the small diagnostic font and four original SPC feedback tones."""
from pathlib import Path
import math
import struct

from PIL import Image, ImageDraw, ImageFont


def error_font():
    data = bytearray()
    font = ImageFont.load_default()
    for code in range(32, 128):
        image = Image.new('L', (14, 16))
        ImageDraw.Draw(image).text((0, 0), chr(code), font=font, fill=255)
        if image.getbbox():
            x0, y0, x1, y1 = image.getbbox()
            image = image.crop((x0, y0, x1, y1))
            image = image.resize((min(7, image.width), min(7, image.height)))
        for y in range(8):
            bits = 0
            if y < image.height:
                for x in range(min(image.width, 8)):
                    bits |= (image.getpixel((x, y)) > 80) << (7 - x)
            data.extend((bits, bits))
    return data


def brr_tone(freq1, freq2, blocks):
    """Encode a decaying chirp as SNES BRR, direct mode with no prediction."""
    data = bytearray()
    phase = 0
    for block in range(blocks):
        data.append(0xb0 | int(block == blocks - 1))
        for pair in range(8):
            byte = 0
            for side in (0, 1):
                f = (block * 16 + pair * 2 + side) / (16 * blocks)
                phase += 2 * math.pi * (freq1 + (freq2 - freq1) * f) / 16000
                level = round(7 * min(1.0, f * 40) * (1 - f) * math.sin(phase))
                byte = (byte << 4) | (level & 15)
            data.append(byte)
    return data


def effects():
    sounds = [(640, 1220, 90), (340, 600, 65), (205, 172, 56), (350, 90, 135)]
    headers = bytearray([len(sounds)])
    data = bytearray()
    for start, end, blocks in sounds:
        offset = 1 + len(sounds) * 16 + len(data)
        headers.extend(struct.pack('<HHBBHHB5x', offset, offset, 54, 54, 0x800, 0, 0xff))
        data.extend(brr_tone(start, end, blocks))
    return headers + data


if __name__ == '__main__':
    fontpath = Path('build/data/font/fixed8x8.gfx_font.tiles')
    fontpath.parent.mkdir(parents=True, exist_ok=True)
    fontpath.write_bytes(error_font())
    Path('build/cp-sounds.bin').write_bytes(effects())
