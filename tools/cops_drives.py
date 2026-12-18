#!/usr/bin/env python3
"""Extract the COPS USA driving tracks and moving-target scripts.

Usage: python cops_drives.py u39.bin u17.bin drives.json

All frame addresses are on the LaserDisc. The position clock counts two
ticks per disc frame. A steering row covers four disc frames. A moving
encounter freezes the drive clock, seeks its own disc scene, and returns
to control_frame + tick // 2 on survival. Event windows are in local
ticks and use after < tick <= through. Rectangles are in arcade gun
coordinates, [left, right, top, bottom] with exclusive right and bottom.
"""
import argparse
import hashlib
import json
from pathlib import Path
from struct import unpack_from

U39_SHA256 = '347142651b384a7163265ade0e4342d262379cedc2336afc8ae466524493b224'
U17_SHA256 = 'b51350fa30b6f524250e03848edd338f30f984c371c8a8ba7fa309f2e9646daf'
NAMES = ('Police Course', 'Canyon Chase', 'Caddy Pursuit', 'Van Heist')


def decode(program, system):
    """Decode U39 (program) and U17 (steering data) bytes to a JSON-ready dict."""
    if hashlib.sha256(program).hexdigest() != U39_SHA256:
        raise ValueError('Expected COPS USA U39 program ROM')
    if hashlib.sha256(system).hexdigest() != U17_SHA256:
        raise ValueError('Expected COPS USA U17 data ROM')
    mem = bytes(0x2000) + program

    def word(p):
        return unpack_from('<H', mem, p)[0]

    def frame(p):
        digits = mem[p:p+5]
        if len(digits) != 5 or max(digits) > 9:
            raise ValueError(f'Invalid disc pointer ${p:04x}')
        return int(''.join(map(str, digits)))

    # $7e21 uses the low two bits of the play counter. Regular Drive
    # always uses group zero (disabled); Drive + Shoot uses group 2/3.
    def events(group, variant):
        p = word(0x82af + 2 * (group * 4 + variant))
        result = []
        for j in range(p, p + 30, 3):
            if mem[j] == 0xff:
                break
            tick, code = unpack_from('>HB', mem, j)
            # $7e80 tests >= against the next event only, so a
            # non-monotone sequence triggers immediately upon resuming.
            result.append(dict(tick=tick, id=code & 31, flags=code & 0xe0))
        return result

    drives = []
    for i, name in enumerate(NAMES):
        # U17's upper 16 KiB contains two 8 KiB pages at $e000. U39
        # $7888 switches VIA PA7 before fetching these five-byte rows.
        bank = 0x4000 if mem[0x7884 + i] & 0x80 else 0x6000
        p = bank + word(0x7dde + 2*i) - 0xe000
        rows = []
        for j in range(p, bank + 0x2000 - 4, 5):
            if system[j+3] == 0xff:
                break
            rows.append(list(system[j:j+5]))
        else:
            raise ValueError(f'No steering end marker in route {i}')
        initial = frame(word(0x7dee + 2*i))
        control = frame(word(0x7de6 + 2*i))
        drives.append(dict(
            id=i, name=name, frame=initial, control_frame=control,
            end_frame=control+4*len(rows), crash_frame=frame(word(0x689b+2*i)),
            pedal_ticks=word(0x7df6+2*i), intro_ticks=word(0x748f+2*i),
            fuel_per_row=mem[0x7a70+i], damage_penalty=mem[0x7a74+i],
            stalled_fuel=mem[0x7a6c+i], rows=rows,
            variants=[events(i, v) for v in range(4)],
        ))

    # $7eea: each moving target has an 8-byte definition. $7f5b reads
    # [duration, dx, dy] triples. A new segment takes one tick to load
    # before the interrupt starts applying its signed steps.
    moving = {}
    for i in range(20):
        ptr, pause, x, y, lead, rx, ry = unpack_from('<H6B', mem, 0x7ffd+8*i)
        t = max(1, lead)
        strikes = []
        windows = []
        p = word(0x8101+2*i)
        while mem[p] != 0xff:
            duration, encoded_dx, dy = unpack_from('<BBb', mem, p)
            p += 3
            if 0x80 <= encoded_dx < 0xa0:
                strikes.append(t)
                encoded_dx &= 0x7f
            dx = encoded_dx if encoded_dx < 128 else encoded_dx - 256
            for step in range(duration + 1):
                if step:
                    x, y = (x+dx) & 255, (y+dy) & 255
                # $8833 accepts center-radius < shot <= center+radius.
                # Keep the visible rectangle, without wrapping into the
                # opposite screen edge when a target enters/leaves.
                rect = [max(0,x-rx+1), min(256,x+rx+1),
                        max(0,y-ry+1), min(256,y+ry+1)]
                if windows and windows[-1]['rect'] == rect and windows[-1]['strikes'] == len(strikes):
                    windows[-1]['through'] = t
                else:
                    windows.append(dict(after=t-1, through=t, rect=rect, strikes=len(strikes)))
                t += 1
        moving[str(i)] = dict(frame=frame(ptr), ticks=t, strike_ticks=strikes,
                              windows=windows, lead_ticks=lead, pause_ticks=pause)

    return dict(
        drives=drives, moving=moving,
        tolerances=list(mem[0x7bd5:0x7bd9]),
        points=list(mem[0x7984:0x798e]),
        fuel=mem[0x656d] + 256*mem[0x6572],
        frames=dict(normal_hit=frame(0x87cc), required_hit=frame(0x890a),
                    required_miss=frame(0x5c00), game_over=frame(0x5c41),
                    success=frame(0x5bec), all_drives=frame(0x5bf1),
                    drive_complete=frame(0x5be7), continue_menu=frame(0x74bf),
                    continue_movie=frame(0x5c4b)),
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('program', type=Path, help='u39.bin')
    ap.add_argument('system', type=Path, help='u17.bin')
    ap.add_argument('output', type=Path, help='JSON output')
    args = ap.parse_args()
    result = decode(args.program.read_bytes(), args.system.read_bytes())
    args.output.write_text(json.dumps(result, separators=(',', ':')) + '\n', encoding='utf-8')
    for d in result['drives']:
        print(f"{d['name']}: {len(d['rows'])} rows, frames {d['control_frame']}..{d['end_frame']-1}")
    print(len(result['moving']), 'moving scenes')


if __name__ == '__main__':
    main()
