#!/usr/bin/env python3
"""Read stationary shooting sequences from the COPS U39 program ROM.

The decoder emits disc addresses, timed target windows, vest strikes and
success/failure branches. Disc frames are *not* zero-based capture offsets.
All times are original game ticks. A new seek starts a local clock at zero.
No arcade code or footage is embedded here.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

U39_SHA256 = '347142651b384a7163265ade0e4342d262379cedc2336afc8ae466524493b224'
# Table at $84ed dispatches commands. Some fit in two bytes, others in four.
SEEK = (0, 11, 14)
PLAY = 1
FIRE = 8
JUMP = 9
END = {
    4: 'dead',
    12: 'clear',
    13: 'strike_play_retry',
    15: 'retry',
    16: 'strike_seek_retry_A',
    17: 'dead',
    18: 'strike_seek_retry_B',
}


def points(x, y, rect):
    """U39 $879d and $890f. Return 0 off-target, else 100..500 points."""
    left, right, top, bottom = rect
    if not (left <= x < right and top <= y < bottom):
        return 0
    quality = 0
    for value, low, high in ((x, left, right), (y, top, bottom)):
        span = (high - low) // 2
        error = abs(value - (low + span))
        while error < span:
            quality += 1
            span //= 2
    return 100 * (1 + min(4, quality // 2))


def decode(data):
    """Decode one supported 32 KiB U39 image and return a JSON-ready dict."""
    if hashlib.sha256(data).hexdigest() != U39_SHA256:
        raise ValueError('Expected the 32 KiB COPS USA U39 program ROM')
    # U39 maps to $2000..$9fff. Use CPU pointers verbatim.
    mem = bytes(0x2000) + data

    def frame(p):
        digits = mem[p:p + 5]
        if len(digits) != 5 or max(digits) > 9:
            raise ValueError(f'Bad disc pointer ${p:04x}')
        return int(''.join(map(str, digits)))

    def ident(p):
        return f'{p:04x}'

    # The first 8 choices use the pointer table at $649e. The two road
    # follow-ups and the last sequence use immediate loads at $631d ff.
    starts = list(struct.unpack_from('<8H', mem, 0x649e))
    starts += [mem[a + 1] | (mem[a + 5] << 8) for a in (0x631d, 0x632a, 0x5e3b)]
    retry = {13: frame(0x85c5), 16: frame(0x85ca), 18: frame(0x85cf)}
    events = {}
    pending = set(starts)
    while pending:
        p = min(pending)
        pending.remove(p)
        if ident(p) in events:
            continue
        cmd, arg, ticks, start, stop, box, hit, reserved = struct.unpack_from('<8H', mem, p)
        event = {'op': cmd}
        events[ident(p)] = event
        if cmd in END:
            event['action'] = END[cmd]
            if cmd in retry:
                event['reaction_frame'] = retry[cmd]
            if cmd == 17:
                event['clear_flag_35'] = True
            if cmd in (13, 16, 18):
                event['strike'] = 1
            continue
        if cmd == JUMP:
            event.update(action='jump', next=ident(arg))
            pending.add(arg)
            continue
        if cmd in SEEK:
            event.update(action='seek_play', frame=frame(arg))
            if cmd == 11:
                event['save_checkpoint'] = True
            elif cmd == 14:
                # $8513 uses $10cd as a three-way state. The first visit
                # plays this entry. The second redirects, later visits
                # enter the same penalty handler as command $0d.
                event.update(second_visit=ident(0x8ccc), later='strike_play_retry',
                             reaction_frame=retry[13])
                pending.add(0x8ccc)
        elif cmd == PLAY:
            event.update(action='resume')
        elif cmd == FIRE:
            event.update(action='vest_hit', strike=1)
        else:
            raise ValueError(f'Unknown command {cmd} at ${p:04x}')
        if reserved or not ticks:
            raise ValueError(f'Invalid record at ${p:04x}')
        event.update(ticks=ticks, next=ident(p + 16))
        pending.add(p + 16)
        if start != 65535 and stop != 65535:
            # $8747..$8767 checks start < tick <= stop. The next
            # transition is processed *after* polling shots ($84e1).
            rect = list(mem[box:box + 4])
            if len(rect) != 4 or rect[0] >= rect[1] or rect[2] >= rect[3]:
                raise ValueError(f'Bad rectangle at ${box:04x}')
            event.update(after=start, through=stop, rect=rect, hit=ident(hit))
            pending.add(hit)
    return dict(entries=list(map(ident, starts)), events=events)


def clips(script):
    """Group normal seek paths with their contiguous playback records.

    Each emitted range describes source ticks on this particular cut.
    The hit and next fields are U39 CPU addresses in script['events'].
    Hits can include bystander/penalty branches. A vest hit activates
    its window only if the player survived the strike.
    """
    events = script['events']
    result = {}
    for start, first in events.items():
        if first['op'] not in SEEK:
            continue
        pos = start
        elapsed = 0
        windows = []
        strikes = []
        while True:
            r = events[pos]
            if pos != start and r['op'] not in (PLAY, FIRE):
                break
            if r['op'] == FIRE:
                strikes.append(elapsed)
            if 'hit' in r:
                end = min(r['through'], r['ticks'])
                if r['after'] < end:
                    windows.append(dict(record=pos, after=elapsed+r['after'],
                                        through=elapsed+end, rect=r['rect'], hit=r['hit'],
                                        strikes=len(strikes)))
            elapsed += r['ticks']
            pos = r['next']
        result[start] = dict(frame=first['frame'], ticks=elapsed, windows=windows,
                             strike_ticks=strikes, next=pos)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('rom', type=Path, help='path to u39.bin')
    ap.add_argument('output', type=Path, help='output JSON file')
    args = ap.parse_args()
    result = decode(args.rom.read_bytes())
    result['clips'] = clips(result)
    args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(f"{len(result['entries'])} entries, {len(result['events'])} event records, "
          f"{len(result['clips'])} disc cuts")


if __name__ == '__main__':
    main()
