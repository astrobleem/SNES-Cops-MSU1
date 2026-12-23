# COPS for SNES MSU-1

## Download & play

**First-time players need both downloads:**

1. [**Download COPS.sfc (ROM)**](https://github.com/astrobleem/SNES-Cops-MSU1/releases/download/v0.2/COPS.sfc)
2. [**Download COPS Converter ZIP**](https://github.com/astrobleem/SNES-Cops-MSU1/releases/download/converter-v0.1/COPS-Converter.zip) to convert your own matching arcade capture. No ROM build or EPROM extraction is required.

[Converter instructions](CONVERTER.md) · [ROM release notes](https://github.com/astrobleem/SNES-Cops-MSU1/releases/tag/v0.2) · [Controls](PLAY.txt)

**Already converted?** Replace only `COPS.sfc`; keep the matching MSU, PCM tracks and saves.

1. Extract the converter ZIP to a writable folder and put the ROM beside `ConvertMedia.cmd`.
2. Install Python 3.11+, Pillow, FFmpeg and a C++17 compiler (Windows: WSL recommended). Allow at least 12 GiB working space.
3. Drag your own matching capture (.001 split ZIP or MP4) onto `ConvertMedia.cmd`, or on Linux/WSL run `python3 tools/convert_media.py "/path/to/capture"`. Follow [the converter instructions](CONVERTER.md) for capture compatibility.
4. Copy the complete `distribution/` folder to your MSU-1 setup.

Drive through four courses and take on shooting encounters across 15 stages. Press **X** on the title screen to jump straight into Caddy Pursuit, where you switch between the wheel and the gun five times.

**The release contains the ROM only.** You also need a matching `COPS.msu` and 159 numbered `COPS-*.pcm` tracks. The repository and release exclude the arcade EPROM dumps, video and audio.

## Play

If you already have the matching COPS media, put `COPS.sfc` beside `COPS.msu` and the numbered PCM files. Keep their names unchanged. Open the ROM on your MSU-1 setup. This version was tested in Snes9x. Tests on FXPAK Pro or sd2snes and physical accessories are still pending.

| Mode | Gamepad controls |
| --- | --- |
| Title | Left or Right to choose the first call, Start to play, Y to toggle Assist, B for controls |
| Driving | Hold Up or A for gas. Steer left or right to line up the blue marker with the gold one. |
| Shooting | Aim with the D-pad, hold Y for fine aim, tap A to fire and B to reload. |
| Pause | Press Start to pause or resume. Press B while paused to exit. |

You can use a SNES Mouse for both driving and shooting. For a Super Scope or blue Konami Justifier, use a pad in port 1 to drive and the gun in port 2 to shoot. See [PLAY.txt](PLAY.txt) for calibration and reload controls.

## Prepare the media

Use the [standalone converter ZIP](https://github.com/astrobleem/SNES-Cops-MSU1/releases/download/converter-v0.1/COPS-Converter.zip) and [converter instructions](CONVERTER.md) above for a first installation. This section describes the lower-level tools. The converter uses the scene plan in `prebuilt/levels.json`; no ROM assembly or EPROM extraction is required. It requires the specific COPS USA capture described below. Other transfers have different edit points and will fail the checksum check.

Use Python 3.11 or newer, Pillow, FFmpeg with H.264 and AAC decoders, and a C++17 compiler such as g++. Allow 8 GiB of working space. Run the commands from the repository root in Linux or WSL.

If you have the matching split capture, place `VID00001.zip.001` and `VID00001.zip.002` together. The recovery tool also accepts the original 907,175,130-byte `VID00001.MP4` as its first argument. Skip recovery if you already have the restored file.

```sh
python3 tools/restore_cops.py VID00001.zip.001 COPS-restored.mp4
```

The restored video has 52,462 visible frames at 30000/1001 fps. Its SHA-256 is `073d164faca47cbaf8bfdd2f9bbe945b097e878219d28c2b03004259489fe7d4`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install Pillow
python3 tools/convert.py COPS-restored.mp4 --plan prebuilt/levels.json --out distribution
cp prebuilt/COPS.sfc distribution/
python3 tools/check_media.py distribution --plan prebuilt/levels.json
```

The command above uses the repository-root prebuilt ROM. A standalone kit uses the separately downloaded ROM instead. Copy the contents of `distribution` into a single game folder. The result contains a 1 MiB HiROM, an MSU file with 11 single-frame interface chapters and 148 movie chapters, and 159 stereo tracks at 44.1 kHz. Track numbers 11 through 15 are intentionally unused. See the [encoder notes](tools/encoding/README.md) for tile and palette limits.

## Build the ROM

The tested environment is x86-64 Linux, Python 3.12, Pillow 13.0, and GNU make. The source ships with the WLA-DX assembler, SPC assembler, and linker used here. Run commands from this directory. In WSL, use a Linux working directory with enough space for the video conversion. Put the original `ROMS.zip` here or set `ROMS` to its path without spaces. The archive must contain the original U39 and U17 binaries.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install Pillow==13.0.0 numpy py65
make -j4 ROMS=ROMS.zip
cmp distribution/COPS.sfc prebuilt/COPS.sfc
cmp build/levels.json prebuilt/levels.json
```

The reference ROM SHA-256 is `b2f654ba45e6b1ebb2a8c2ef03338bbc56c283942d7b8d9abdacbd8e923eecbe`. Keep the reference media with this ROM. Changes to the chapter order or durations require rebuilding the media too.

## What the SNES version changes

The game decodes the drives and encounters from the two EPROMs during the build. Its SNES code handles steering, fuel, damage, branching, score, aiming, retries and the HUD. The capture starts 190 disc frames into the address map. The scene compiler adjusts three late night cuts to fit the recorded action and opens the stairway shot before its original deadline.

* The 15-stage route has two opening orders. Each mixed pursuit uses a fixed encounter sequence. The dashboard switches from fuel to ammunition during a cutaway, then restores steering at the saved point on the road.
* The two mixed drives are Caddy Pursuit with five encounters and Van Heist with ten. Police Course and Canyon Chase are driving only. The final showdown ends on the third successful shot.
* Assist, the score, fuel consumption, the route, and the three-shot ending are SNES design choices. The cabinet's coin and service modes, separate music disc, and alternate randomized routes are outside this build. Audio uses the supplied recording and synthesized SPC feedback.

## Checks

Run the following after a ROM build. The last command needs the matched media and a Snes9x libretro core. It can also use a path to the extracted COPS folder in place of `distribution`.

```sh
python3 tools/check_drives.py ROMS.zip
python3 tools/check_gun.py ROMS.zip
python3 tools/encoding/test_encoding.py
python3 tools/check.py /path/to/snes9x_libretro.so distribution
```

The first two tests run the relevant 6502 routines in py65 and compare the decoded source tables before the SNES timing adjustments. The emulator harness reads RAM to choose inputs. It controls the game through libretro, with no writes to game RAM. The pad-only mixed test cleared five encounters. Both complete routes passed with an emulated pad and Super Scope. The mouse and blue Justifier have input tests. Physical console timing, SD-card seek latency and CRT aim still need testing.

The engine derives from astrobleem/SNES-CrimePatrol at a7d9783d1afb2fce6d892a2036ea833b458bb866. See LICENSE-VideoPlayer and tools/wla-dx-9.5-svn/LICENSE for component terms. Original EPROM dumps and source recordings are separate inputs and are excluded from the source archive.

## Attract mode and Justifier tracking

The new attract mode alternates driving and shooting clips. Press Start to play or trigger to return to the title. Leave the title menu idle for about 25 seconds. The blue Justifier reticle holds steady for movement up to three pixels per axis. Shots and calibration use fresh beam coordinates.
