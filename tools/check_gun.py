#!/usr/bin/env python3
"""Compare target boundaries, score and branches with the supplied ROM via py65."""
import argparse
from pathlib import Path
import struct

from py65.devices.mpu6502 import MPU
from cops_gun import decode, points


def check(blob):
    events = decode(blob)['events']
    ram = bytearray(65536)
    ram[0x2000:0xa000] = blob
    cpu = MPU(memory=ram)

    # Run the actual dispatcher. Skip hardware I/O and delays, retaining
    # the registers that identify the destination frame for each seek.
    stubs = {0x2579, 0x362a, 0x35a2, 0x3987, 0x5838, 0x584f, 0x71af, 0x741b}

    def dispatch(addr, event, visit, damage):
        ram[0x284], ram[0x32], ram[0x33], ram[0x35] = 0, 0, damage, 1
        ram[0x10cd] = visit
        ram[0x28:0x2a] = bytes(2)
        struct.pack_into('<H', ram, 0x22, int(addr, 16))
        cpu.pc, cpu.sp, cpu.p = 0x84bf, 0xff, 0x20
        seeks = []
        for _ in range(500):
            if cpu.pc == 0x84da:
                break
            if ram[cpu.pc] == 0x20:
                dest, = struct.unpack_from('<H', ram, cpu.pc + 1)
                if dest not in stubs:
                    raise AssertionError((addr, hex(dest)))
                if dest in (0x5838, 0x584f):
                    p = cpu.x + 256 * cpu.y
                    actual = int(''.join(map(str, ram[p:p+5])))
                    seeks.append((dest, actual))
                cpu.pc += 3
            else:
                cpu.step()
        else:
            raise RuntimeError(f'Dispatch timed out at ${cpu.pc:04x}')

        action = event['action']
        target = addr
        if action == 'jump':
            target = event['next']
        if 'second_visit' in event:
            if visit == 1:
                action, target = 'jump', event['second_visit']
            if visit >= 2:
                action = event['later']
        strike = 1 if action.startswith('strike_') else event.get('strike', 0)
        expected_damage = 3 if action == 'dead' else damage + strike
        expected_status = 0
        if action == 'dead' or (action == 'vest_hit' and expected_damage == 3):
            expected_status = 1
        if action == 'retry' or action.startswith('strike_'):
            expected_status = 2
        if action == 'clear':
            expected_status = 255
        expected_seeks = []
        if action == 'seek_play':
            expected_seeks.append((0x584f, event['frame']))
        if action.startswith('strike_'):
            kind = 0x5838 if action.startswith('strike_seek_') else 0x584f
            expected_seeks.append((kind, event['reaction_frame']))
        checkpoint = int(addr, 16) if event.get('save_checkpoint') else 0
        actual = (ram[0x32], ram[0x33], ram[0x35], ram[0x284],
                  int.from_bytes(ram[0x22:0x24], 'little'),
                  int.from_bytes(ram[0x28:0x2a], 'little'), seeks)
        expected = (expected_status, expected_damage, int(not event.get('clear_flag_35')),
                    int(action != 'jump'), int(target, 16), checkpoint, expected_seeks)
        if actual != expected:
            raise AssertionError((addr, event, visit, damage, actual, expected))

    dispatches = 0
    for addr, event in events.items():
        for visit in range(3 if 'second_visit' in event else 1):
            for damage in (0, 1, 2):
                dispatch(addr, event, visit, damage)
                dispatches += 1
    print(f'Passed {dispatches} control-flow comparisons across {len(events)} records')

    def fire(addr, tick, x, y):
        struct.pack_into('<H', ram, 0x22, int(addr, 16))
        struct.pack_into('<H', ram, 0x2a, tick)
        ram[0x281] = x
        ram[0x282] = y
        ram[0x86] = 0x30
        cpu.pc, cpu.sp, cpu.p = 0x8747, 0xff, 0x20
        for _ in range(500):
            if cpu.pc == 0x8791:
                return 0, None
            if cpu.pc == 0x8788:
                assert ram[0x2a:0x2c] == bytes(2)
                branch, = struct.unpack_from('<H', ram, 0x22)
                return 100 * (ram[0x86] - 0x30), f'{branch:04x}'
            cpu.step()
        raise RuntimeError(f'Routine timed out at ${cpu.pc:04x}')

    tests = records = 0
    for addr, event in events.items():
        if 'hit' not in event:
            continue
        records += 1
        l, r, t, b = event['rect']
        cx, cy = (l+r)//2, (t+b)//2
        a, z = event['after'], event['through']
        checks = {(i, cx, cy) for i in [a, a+1, z, z+1]}
        for x in (l-1, l, l+1, cx-1, cx, cx+1, r-1, r):
            for y in (t-1, t, t+1, cy-1, cy, cy+1, b-1, b):
                if 0 <= x <= 255 and 0 <= y <= 255:
                    checks.add((z, x, y))
        for tick, x, y in sorted(checks):
            expected = points(x, y, event['rect']) if a < tick <= z else 0
            branch = event['hit'] if expected else None
            actual = fire(addr, tick, x, y)
            if actual != (expected, branch):
                raise AssertionError((addr, tick, x, y, actual, (expected, branch)))
            tests += 1
    print(f'Passed {tests} original 6502 comparisons across {records} target records')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    from game import read_roms
    parser.add_argument('roms', type=Path)
    check(read_roms(parser.parse_args().roms)[0])
