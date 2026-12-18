"""SNES Mode 1, 256x160, 8 palettes and 512 patterns. No global frame state."""
from __future__ import annotations

import ctypes
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import threading

_library = None
_lock = threading.Lock()


def _build():
    source = Path(__file__).with_name('frame.cpp').resolve()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    suffix = '.dll' if os.name == 'nt' else '.dylib' if sys.platform == 'darwin' else '.so'
    output = source.parent / '__pycache__' / f'frame-{platform.machine()}-{digest}{suffix}'
    if output.exists():
        return output
    output.parent.mkdir(exist_ok=True, parents=True)
    compiler = os.environ.get('CXX') or shutil.which('g++') or shutil.which('clang++')
    if not compiler and os.name == 'nt':
        compiler = shutil.which('cl')
    if not compiler:
        raise RuntimeError('Install g++, clang++ or use an MSVC developer prompt to build the video encoder.')
    with tempfile.TemporaryDirectory(dir=output.parent) as dirname:
        local = Path(dirname) / output.name
        if Path(compiler).stem.lower() == 'cl':
            args = ['/nologo', '/EHsc', '/std:c++17', '/O2', '/LD', str(source), '/Fe:'+str(local)]
        else:
            args = ['-O3', '-std=c++17', '-shared', '-fPIC', str(source), '-o', str(local)]
            if os.name == 'nt':
                args.extend(['-static-libgcc','-static-libstdc++'])
        subprocess.run([compiler,*args], cwd=dirname, check=True)
        # Each worker compiles into a private directory. Only publish a
        # completed library, even when several processes start together.
        if not output.exists():
            try:
                local.replace(output)
            except PermissionError:
                if not output.is_file():
                    raise
    return output


def prepare():
    """Optionally call before starting an encoder pool to avoid repeated builds."""
    global _library
    with _lock:
        if _library is None:
            lib = ctypes.CDLL(str(_build()))
            lib.encode_snes.argtypes = [ctypes.c_char_p] + [ctypes.c_void_p]*3
            lib.encode_snes.restype = ctypes.c_int
            _library = lib


def encode_frame(rgb):
    """Return (planar 4bpp tiles, 640 LE tilemap words, 128 LE BGR555 colors).

    rgb is row-major packed RGB24. ctypes releases the GIL during conversion,
    so a ThreadPoolExecutor can encode whole frames in parallel.
    """
    if not isinstance(rgb, bytes):
        rgb = bytes(rgb)
    if len(rgb) != 256*160*3:
        raise ValueError('Expected 256x160 RGB24')
    if _library is None:
        prepare()
    tiles = ctypes.create_string_buffer(512*32)
    entries = ctypes.create_string_buffer(1280)
    palette = ctypes.create_string_buffer(256)
    n = _library.encode_snes(rgb, tiles, entries, palette)
    if not 1 <= n <= 512:
        raise RuntimeError(f'SNES frame conversion failed ({n})')
    return tiles.raw[:32*n], entries.raw, palette.raw
