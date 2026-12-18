#!/usr/bin/env python3
"""Run the COPS SNES build against its MSU video and PCM tracks in Snes9x.

    python tools/check.py /path/to/snes9x_libretro.so distribution

WRAM is read only. The harness operates the console through libretro inputs.
Use the symbol file and levels.json produced by the same build as the ROM.
"""

import argparse
import ctypes as c
import json
import os
from pathlib import Path
import struct

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

# libretro.h IDs. Snes9x registers Scope and Justifier as lightgun subclasses 1 and 2.
PAD, MOUSE, LIGHTGUN, SCOPE, JUSTIFIER = 1, 2, 4, 0x104, 0x204
B, Y, SELECT, START, UP, DOWN, LEFT, RIGHT, A, X = range(10)
M_LEFT, M_RIGHT = 2, 3
FIRE, CURSOR, PAUSE, OFFSCREEN = 2, 3, 6, 15
SYSTEM_RAM = 2

MENU, DRIVE, SHOOT, RETRY, RESULT, HELP, MOVIE = range(7)
DEVICES = dict(pad=PAD, mouse=MOUSE, scope=SCOPE, justifier=JUSTIFIER)


def read_symbols(path):
    """WLA emits absolute WRAM labels as bbbb:7exxxx or bbbb:7fxxxx."""
    symbols = {}
    for line in path.read_text().splitlines():
        if line[4:7] in (':7e', ':7f'):
            addr, name = line.split()[:2]
            symbols[name] = int(addr.split(':')[1], 16) - 0x7e0000
    return symbols


class GameInfo(c.Structure):
    _fields_ = [('path', c.c_char_p), ('data', c.c_void_p), ('size', c.c_size_t), ('meta', c.c_char_p)]


class Console:
    """Minimal libretro frontend. Ports in the callback are zero-based."""

    def __init__(self, core_path, path, symbols, ports):
        self.symbols = symbols
        self.path = path
        self.ports = ports
        self.tick_count = 0
        self.frame = None
        self.peak = 0
        self.buttons = {}
        self.aim = (128, 80)
        self.callbacks = []
        core = self.core = c.CDLL(str(core_path.resolve()))
        ptr, ui, size = c.c_void_p, c.c_uint, c.c_size_t

        def register(name, fn, *types):
            callback = c.CFUNCTYPE(*types)(fn)
            self.callbacks.append(callback)
            getattr(core, 'retro_set_' + name)(callback)

        def environment(cmd, data):
            if cmd == 15 and data:  # RETRO_ENVIRONMENT_GET_VARIABLE
                option = (c.c_char_p * 2).from_address(data)
                if option[0] in (b'snes9x_superscope_crosshair', b'snes9x_justifier1_crosshair'):
                    # Compare the actual game reticle without the host overlay.
                    option[1] = b'0'
                    return True
            return cmd in (10, 11, 18, 35, 36)

        register('environment', environment, c.c_bool, ui, ptr)
        register('video_refresh', self.video, None, ptr, ui, ui, size)
        register('audio_sample', lambda l, r: None, None, c.c_int16, c.c_int16)
        register('audio_sample_batch', self.audio, size, ptr, size)
        register('input_poll', lambda: None, None)
        register('input_state', lambda p, d, i, b: self.buttons.get((p, d, b), 0),
                 c.c_int16, ui, ui, ui, ui)
        rom = path.read_bytes()
        checksum = sum(rom) & 0xffff
        if struct.unpack_from('<HH', rom, 0xffdc) != (checksum ^ 0xffff, checksum):
            raise AssertionError('Invalid HiROM checksum')
        core.retro_init()
        self.buf = c.create_string_buffer(rom)
        info = GameInfo(os.fsencode(path.resolve()), c.addressof(self.buf), len(rom), None)
        core.retro_load_game.restype = c.c_bool
        if not core.retro_load_game(c.byref(info)):
            core.retro_deinit()
            raise RuntimeError('Snes9x failed to load ROM')
        self.pal = bool(core.retro_get_region())
        self.height = 224
        core.retro_get_memory_data.restype = ptr
        core.retro_get_memory_size.restype = size
        addr = core.retro_get_memory_data(SYSTEM_RAM)
        if not addr or core.retro_get_memory_size(SYSTEM_RAM) < 0x20000:
            self.close()
            raise RuntimeError('Snes9x did not expose WRAM')
        self.ram = (c.c_ubyte * 0x20000).from_address(addr)
        for index, device in enumerate(ports):
            core.retro_set_controller_port_device(index, device)

    def video(self, data, width, height, pitch):
        if data:
            self.height = height
            pixels = (c.c_uint16 * (height * pitch // 2)).from_address(data)
            self.frame = np.ctypeslib.as_array(pixels).reshape(height, -1)[:, :width].copy()

    def audio(self, data, n):
        if n:
            samples = (c.c_int16 * (n * 2)).from_address(data)
            self.peak = max(self.peak, int(np.abs(np.ctypeslib.as_array(samples)).max()))
        return n

    def close(self):
        self.core.retro_unload_game()
        self.core.retro_deinit()

    def word(self, name):
        return struct.unpack_from('<H', self.ram, self.symbols[name])[0]

    def position(self):
        return self.word('pointerPixelX'), self.word('pointerPixelY')

    def check_reticle(self):
        x, y = self.position()
        # The gold center of the sprite must land on the selectable pixel.
        pixel = self.frame[self.word('pointerTop') + y, x]
        self.require(pixel & 0xffdf == 0xfe8b, f'Wrong reticle center at {(x, y)}')

    def require(self, condition, message):
        if not condition:
            fields = ('cpState', 'cpStage', 'cpScene', 'cpClock', 'cpActive', 'cpWindow',
                      'cpScore', 'cpLives', 'cpAmmo', 'cpFuel', 'cpSteer', 'cpTarget', 'cpPaused',
                      'pointerDevice', 'pointerPixelX', 'pointerPixelY', 'GLOBAL.currentChapter',
                      'GLOBAL.currentFrame')
            details = ' '.join(f'{k}={self.word(k)}' for k in fields if k in self.symbols)
            raise AssertionError(f'Tick {self.tick_count} on ports {self.ports}: {message}\n{details}')

    def tick(self, *, pad=(), mouse=(), delta=(0, 0), scope=(), justifier=(), aim=None):
        self.buttons.clear()
        for p, device in enumerate(self.ports):
            if device == PAD:
                self.buttons.update({(p, PAD, button): 1 for button in pad})
            elif device == MOUSE:
                self.buttons[p, MOUSE, 0], self.buttons[p, MOUSE, 1] = delta
                self.buttons.update({(p, MOUSE, button): 1 for button in mouse})
            elif device in (SCOPE, JUSTIFIER):
                # The Justifier samples the beam between button presses too.
                if aim is not None:
                    self.aim = aim
                buttons = scope if device == SCOPE else justifier
                # Send the centre of each pixel in libretro's full-screen coordinates.
                top = self.word('pointerTop')
                self.buttons[p, LIGHTGUN, 13] = int((self.aim[0] + 0.5) * 65535 / 256) - 32767
                self.buttons[p, LIGHTGUN, 14] = int((self.aim[1] + top + 0.5) * 65535 / self.height) - 32767
                self.buttons.update({(p, LIGHTGUN, button): 1 for button in buttons})
        self.core.retro_run()
        self.tick_count += 1

    def idle(self, ticks=5):
        for _ in range(ticks):
            self.tick()

    def wait(self, limit=240, **fields):
        for _ in range(limit):
            if all(self.word(k) == v for k, v in fields.items()):
                return
            self.tick()
        self.require(False, f'Timed out waiting for {fields}')

    def tap(self, **inputs):
        self.tick(**inputs)
        self.idle(5)

    def move(self, x, y):
        """Mouse deltas are signed magnitudes limited to 127 per packet."""
        for _ in range(6):
            old_x, old_y = self.position()
            if (x, y) == (old_x, old_y):
                return
            delta = tuple(max(-127, min(127, d)) for d in (x - old_x, y - old_y))
            self.tick(delta=delta)
            self.idle(3)
        self.require(self.position() == (x, y), f'Expected pointer at {(x, y)}')

    def boot(self):
        self.idle(100)
        self.require(self.frame is not None and self.frame.shape == (224, 256),
                     'Expected 256x224 output')
        self.require(self.word('cpState') == MENU and self.frame.any(), 'Expected visible title')
        self.require(self.word('pointerTop') == (31 if self.pal else 26), 'Incorrect video origin')


def start(g, shooting):
    g.tap(pad=(RIGHT if shooting else LEFT,))
    g.tap(pad=(START,))
    g.wait(cpState=SHOOT if shooting else DRIVE, cpStage=32 if shooting else 0)
    g.idle()


def pause(g, action):
    g.tap(**action)
    g.wait(cpPaused=1)
    g.idle(5)
    frozen = g.word('GLOBAL.currentFrame')
    g.idle(20)
    g.require(frozen == g.word('GLOBAL.currentFrame'), 'Movie ran through a pause')
    g.tap(**action)
    g.wait(cpPaused=0)
    g.idle(14)
    g.require(frozen < g.word('GLOBAL.currentFrame'), 'Movie did not resume')


def center(g):
    """Convert the game's inclusive normalized target into a video pixel."""
    x, right, y, bottom = (g.word(k) for k in ('cpLeft', 'cpRight', 'cpTop', 'cpBottom'))
    g.require(x <= right <= 100 and y <= bottom <= 100, 'Invalid hit rectangle')
    return ((x + right) * 255 + 100) // 200, ((y + bottom) * 159 + 100) // 200


def gun(g, device, *buttons, aim=None):
    g.tick(aim=aim, **{device: buttons})


def reload(g, device):
    if device == 'pad':
        g.tap(pad=(B,))
    elif device == 'mouse':
        g.tap(mouse=(M_RIGHT,))
    else:
        gun(g, device, FIRE, OFFSCREEN)
        for _ in range(5):
            gun(g, device, OFFSCREEN)
    g.wait(cpAmmo=6, limit=24)


def aim_pad(g, pos):
    # Move in groups, releasing the button before reading its latched position.
    for _ in range(4):
        px, py = g.position()
        delta = pos[0] - px, pos[1] - py
        axis = 0 if abs(delta[0]) >= abs(delta[1]) else 1
        distance = abs(delta[axis])
        if distance <= 2:
            return
        button = ((LEFT, RIGHT), (UP, DOWN))[axis][delta[axis] > 0]
        for _ in range((distance + 1) // 3):
            g.tick(pad=(button,))
        g.idle(3)
    g.require(False, 'Could not center the gamepad cursor')


def check_device(g, device):
    if device == 'pad':
        g.wait(cpDifficulty=1)
        g.tap(pad=(Y,))
        g.wait(cpDifficulty=0)
        g.tap(pad=(Y,))
        g.wait(cpDifficulty=1)
        g.tap(pad=(B,))
        g.wait(cpState=HELP)
        g.tap(pad=(B,))
        g.wait(cpState=MENU)
        start(g, False)
        pause(g, dict(pad=(START,)))
        g.tap(pad=(START,))
        g.wait(cpPaused=1)
        g.tap(pad=(B,))
        g.wait(cpState=MENU)
    elif device == 'mouse':
        g.move(190, 97)
        g.wait(pointerDevice=1)
        g.check_reticle()
    else:
        g.wait(**{device + 'Detected': 1})
        gun(g, device, CURSOR, aim=(190, 97))
        g.idle(6)
        g.wait(pointerPixelX=190, pointerPixelY=97)
        g.check_reticle()
    if device == 'pad':
        start(g, True)
    else:
        if device == 'mouse':
            g.tap(mouse=(M_LEFT,))
        else:
            gun(g, device, FIRE)
        g.wait(cpState=SHOOT, cpStage=32)
        g.idle(8)
    g.require(g.word('cpAmmo') == 6 and g.word('cpScore') == 0,
              'Menu input leaked into first encounter')
    action = {'pad': dict(pad=(START,)), 'mouse': dict(mouse=(M_LEFT, M_RIGHT)),
              'scope': dict(scope=(PAUSE,)), 'justifier': dict(justifier=(PAUSE,))}
    pause(g, action[device])
    g.wait(cpActive=1, cpWindow=1, limit=500)
    g.require(g.word('cpScore') == 0 and g.word('cpAmmo') == 6, 'Pause spent ammo')
    target = center(g)
    old = g.word('cpScene')
    if device == 'pad':
        aim_pad(g, target)
        g.tick(pad=(A,))
    elif device == 'mouse':
        g.move(*target)
        g.tick(mouse=(M_LEFT,))
    else:
        gun(g, device, FIRE, aim=target)
    g.idle(8)
    g.wait(cpAmmo=5, limit=18)
    g.require(g.word('cpScore') > 0 and old != g.word('cpScene'), 'Shot did not branch')
    g.require(g.word('cpLives') == 3, 'Took a hit on the first encounter')
    g.check_reticle()
    before = g.word('cpScore')
    reload(g, device)
    g.require(before == g.word('cpScore'), 'Reload changed score')
    g.require(g.peak > 4, 'No movie audio')


def drive(g):
    error = g.word('cpTarget') - g.word('cpSteer')
    buttons = [A]
    if g.word('cpActive') and abs(error) > 4:
        buttons.append(RIGHT if error > 0 else LEFT)
    g.tick(pad=buttons)


def mixed(g, verbose=False):
    """X starts Caddy Pursuit. Use just the D-pad for steering and aiming."""
    g.tap(pad=(X,))
    g.wait(cpState=DRIVE, cpStage=12)
    encounters, hits = set(), 0
    old_scene = None
    for _ in range(9000):
        if g.word('cpStage') == 14:
            break
        state, scene = g.word('cpState'), g.word('cpScene')
        if old_scene != scene and verbose:
            print('  ', g.tick_count, scene, 'vest', g.word('cpLives'), 'ammo',
                  g.word('cpAmmo'), 'score', g.word('cpScore'), g.position(), flush=True)
        old_scene = scene
        if state == DRIVE:
            drive(g)
        elif state == SHOOT:
            encounters.add(scene)
            active = g.word('cpActive') and g.word('cpWindow')
            if active:
                x, y = g.word('pointerNormX'), g.word('pointerNormY')
                if (g.word('cpLeft') + 2 <= x <= g.word('cpRight') - 2 and
                        g.word('cpTop') + 2 <= y <= g.word('cpBottom') - 2):
                    before = g.word('cpScore')
                    g.tap(pad=(A,))
                    if g.word('cpScore') > before:
                        hits += 1
                    continue
            tx, ty = center(g) if active else (128, 80)
            px, py = g.position()
            buttons = []
            if abs(tx - px) > 4:
                buttons.append(RIGHT if tx > px else LEFT)
            if abs(ty - py) > 4:
                buttons.append(DOWN if ty > py else UP)
            g.tick(pad=buttons)
        else:
            g.require(state == MOVIE, 'Caddy Pursuit interrupted')
            g.tick()
    g.require(g.word('cpStage') == 14 and len(encounters) == 5 and hits == 5,
              f'Expected five Caddy Pursuit hits. Got {hits} in {len(encounters)} encounters')
    print('  Pad steered and cleared all five moving targets')


def check_retry(g):
    # No inputs. The first on-foot suspect must eventually exhaust the vest.
    start(g, True)
    initial = g.word('cpScene')
    g.wait(cpState=RETRY, limit=1800)
    g.idle(12)
    g.tap(pad=(START,))
    g.wait(cpState=SHOOT, cpScene=initial, cpLives=3, cpScore=0)
    g.require(g.word('cpAmmo') == 6, 'Retry did not restore ammunition')


def campaign(g, plan, shooting=False, verbose=False):
    chapters = {n['id']: n for n in plan['chapters']}
    start(g, shooting)
    first_stage = 32 if shooting else 0
    seen, passed = [], set()
    shots, reloads = 0, 0
    last, progress = None, 0
    # This upper bound includes alternate branches that cannot all play in one run.
    limit = sum(n['count'] for n in chapters.values()) * 4
    while g.tick_count < limit:
        state, stage, scene = (g.word(k) for k in ('cpState', 'cpStage', 'cpScene'))
        if state == RESULT:
            break
        g.require(state in (DRIVE, SHOOT, MOVIE), 'Unplanned menu or retry')
        if stage not in seen:
            g.require(stage == first_stage + len(seen)*2, 'Skipped stage')
            g.require(scene == plan['stages'][stage//2], 'Unexpected stage entry')
            seen.append(stage)
            print(f'  stage {len(seen):2}  chapter {scene:3}  score {g.word("cpScore")}', flush=True)
        node = chapters[scene]
        g.require(node['kind'] == state, 'Wrong controls for movie')
        passed.add(scene)
        current = (scene, g.word('cpClock'))
        if last != current:
            if verbose and (not last or last[0] != scene):
                print('  ', g.tick_count, scene, node['name'], 'vest', g.word('cpLives'),
                      'ammo', g.word('cpAmmo'), 'score', g.word('cpScore'), flush=True)
            last, progress = current, g.tick_count
        g.require(g.tick_count - progress < 120, 'Playback stalled')
        if state == DRIVE:
            drive(g)
        elif state == SHOOT:
            # Deliberately reload even before the first picture of an encounter.
            # This used to lose the off-screen trigger after a Van Heist cut.
            if g.word('cpAmmo') == 0 and not node['flags'] & 1:
                reload(g, 'scope')
                reloads += 1
            elif g.word('cpActive') and g.word('cpWindow'):
                # Aim with the Scope only when a live target is present.
                # A trigger on a decoy takes an entirely different branch.
                gun(g, 'scope', FIRE, aim=center(g))
                g.idle(4)
                shots += 1
            else:
                g.tick()
        else:
            g.tick()
    g.require(g.word('cpState') == RESULT, 'Campaign exceeded time limit')
    g.idle(12)
    g.require(g.word('GLOBAL.currentChapter') == 8, 'Did not finish the three-shot finale')
    g.require(len(seen) == 15 and shots >= 3, 'Campaign incomplete')
    g.require(g.peak > 4, 'Missing PCM')
    print(f'  {len(seen)} stages, {len(passed)} chapters, {shots} trigger pulls, '
          f'{reloads} reloads, {g.word("cpScore")} points')
    g.tap(pad=(START,))
    g.wait(cpState=MENU)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('core', type=Path)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'distribution')
    tests = [*DEVICES, 'retry', 'mixed', 'drive-first', 'shoot-first']
    ap.add_argument('--only', choices=tests)
    ap.add_argument('--verbose', action='store_true')
    args = ap.parse_args()
    rom = args.folder/'COPS.sfc'
    symbols = read_symbols(ROOT/'build/COPS.sym')
    plan = json.loads((ROOT/'build/levels.json').read_text())
    if (ROOT/'build/COPS.sfc').read_bytes() != rom.read_bytes():
        ap.error('The test ROM must match the symbol build in build/')
    if not rom.with_suffix('.msu').is_file():
        ap.error('MSU file missing')
    for name in ([args.only] if args.only else tests):
        port2 = DEVICES.get(name, PAD if name == 'mixed' else SCOPE)
        g = Console(args.core, rom, symbols, (PAD, port2))
        try:
            g.boot()
            if name in DEVICES:
                check_device(g, name)
            elif name == 'mixed':
                mixed(g, args.verbose)
            elif name == 'retry':
                check_retry(g)
            else:
                campaign(g, plan, name == 'shoot-first', args.verbose)
            print('PASS', name, f'({g.tick_count} ticks)', flush=True)
        finally:
            g.close()


if __name__ == '__main__':
    main()
