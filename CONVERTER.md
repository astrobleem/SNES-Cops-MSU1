# COPS converter: start here

This kit creates a matched MSU-1 video and audio set for the prebuilt COPS
ROM, without assembling the ROM or extracting EPROMs. No arcade video,
audio, EPROMs or SNES ROM are included in this converter ZIP.

1. Extract to a writable folder. Download
   [COPS.sfc (v0.2)](https://github.com/astrobleem/SNES-Cops-MSU1/releases/download/v0.2/COPS.sfc)
   separately and place it beside `ConvertMedia.cmd`.
2. Install Python 3.11+, Pillow, FFmpeg (H.264 and AAC decoders), and a C++17
   compiler. Allow at least 12 GiB of free working space. On Windows, WSL
   with Ubuntu is the recommended route. Inside its terminal, install:

   ```sh
   sudo apt update
   sudo apt install python3 python3-pil ffmpeg g++
   ```

3. Use your own matching COPS USA capture. The supported capture is
   `VID00001.zip.001` plus `VID00001.zip.002` (keep both in one folder), or
   the original 907,175,130-byte `VID00001.MP4`. If you already recovered
   the single 52,462-frame lap with `restore_cops.py`, use that restored MP4
   instead. Other captures differ in edit points and are rejected.
4. In Windows Explorer, drag the .001 file or MP4 onto
   `ConvertMedia.cmd`. This runs the converter inside WSL. On Linux,
   or from a WSL shell in the extracted kit directory, run:

   ```sh
   python3 tools/convert_media.py "/path/to/VID00001.zip.001"
   ```

   This performs restoration as needed, converts video and sound, checks
   the complete MSU and each PCM track, then creates `distribution/`.
   If an earlier distribution already exists, choose a fresh output with
   `--output new-folder`. Conversion may take hours; `--workers 2` reduces
   parallel encoding resource use.
5. Copy the contents of `distribution/` to a single game folder on your
   SD card. Keep `COPS.sfc`, `COPS.msu` and all 159 numbered PCM tracks
   together. See [PLAY.txt](PLAY.txt) for controls.

Already converted? Replace the ROM only, keeping the existing matching
video, audio and save files. Do not reconvert unless the existing media
is incompatible.
