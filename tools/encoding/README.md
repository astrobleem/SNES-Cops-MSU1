# COPS video encoder

The host converter needs Python 3.10+ and a C++17 compiler. Use g++ or clang++ on Linux or macOS. On Windows, run the converter in an MSVC x64 developer prompt or put 64-bit MinGW-w64 g++ on PATH. Use a compiler matching your Python architecture. Set CXX to the executable path to choose a specific compiler.

The first conversion compiles frame.cpp to a local shared library under tools/encoding/__pycache__/. That directory must be writable. The filename includes a digest of the source and the machine architecture. The SNES and the finished game files have no compiler dependency.

With tools on the Python import path, call `encoding.prepare()` before starting a worker pool. Each `encoding.encode_frame(rgb)` call takes one packed RGB24 frame of 256×160 pixels in scanline order. Calls release the GIL and can run concurrently. Preserve source order when writing frames.

The encoder returns three byte strings in this order.

1. Up to 512 planar 4bpp patterns, each 32 bytes
2. A 32×20 tilemap, 1,280 bytes in little-endian order
3. Eight 16-entry BGR555 palettes, 256 bytes total

Every pixel uses an opaque index. The encoder fits colors on the SNES grid, rechecks palette choices per tile, and shares identical or reflected patterns. When more than 512 patterns are needed, it ranks candidate substitutions by added color error and checks textured replacements in all four orientations. This avoids arbitrarily dropping tiles at the bottom of the image.

For an independent round trip and a parallel encoding test, run `python tools/encoding/test_encoding.py` from the project root.
