"""Check a complete COPS folder against the chapter plan and SNES limits."""
from argparse import ArgumentParser
import json
from mmap import mmap, ACCESS_READ
from pathlib import Path
import struct


def check(folder, plan):
    def require(test, message):
        if not test:
            raise ValueError(message)

    chapters = json.loads(plan.read_text())['chapters']
    expected = {c['id']: c['count'] for c in chapters}
    expected.update({i: 1 for i in range(11)})
    rom = (folder/'COPS.sfc').read_bytes()
    c = sum(rom) & 65535
    require(len(rom) == 1048576 and
            struct.unpack_from('<HH', rom, 0xffdc) == (c ^ 65535, c), 'ROM checksum')
    frames = 0
    with (folder/'COPS.msu').open('rb') as f, mmap(f.fileno(), 0, access=ACCESS_READ) as data:
        magic, title, depth, fps, slots, flags = struct.unpack_from('<6s21sBBHB', data)
        require((magic, title.rstrip(), depth, fps, slots, flags) ==
                (b'S-MSU1', b'COPS', 5, 24, max(expected)+1, 0), 'MSU header')
        dummy = 32 + 4 * slots
        require(data[dummy:dummy+4] == bytes((255, 0, 0, 0)), 'Unused chapter marker')
        header = dummy + 4
        pos = header + 4*(len(expected) + sum(expected.values()))
        for i, addr in enumerate(struct.unpack_from(f'<{slots}I', data, 32)):
            if i not in expected:
                require(addr == dummy, f'Unused chapter {i}')
                continue
            n = expected[i]
            require(addr == header and struct.unpack_from('<I', data, addr)[0] ==
                    (n << 8) | i, f'Chapter {i}')
            header += 4*(n+1)
            pcm = folder/f'COPS-{i}.pcm'
            samples = 1840 if i < 11 else (n*44100*1001+12000)//24000
            with pcm.open('rb') as track:
                require(track.read(8) == b'MSU1'+bytes(4) and
                        pcm.stat().st_size == 8+samples*4, pcm.name)
            for j, off in enumerate(struct.unpack_from(f'<{n}I', data, addr+4)):
                frame_id, lengths = struct.unpack_from('<HI', data, off)
                tm = (lengths & 2047)*2
                patterns = (lengths >> 11) & 2047
                pal = (lengths >> 22)*2
                require(off == pos and frame_id == j and tm == 1280 and
                        0 < patterns <= 512 and 0 < pal <= 256 and pal % 32 == 0,
                        f'Chapter {i}, frame {j}')
                pos += 6+tm+32*patterns+pal
                frames += 1
        require(pos == len(data), 'MSU byte count')
    print('Verified ROM checksum,', len(expected), 'tracks and', frames, 'MSU frames')


if __name__ == '__main__':
    ap = ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=Path('distribution'))
    ap.add_argument('--plan', type=Path, default=Path('build/levels.json'))
    args = ap.parse_args()
    check(args.folder, args.plan)
