"""Convert your own matching COPS capture using the separately downloaded ROM."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import tempfile

from check_media import check
from convert import build
from restore_cops import restore

ROOT = Path(__file__).resolve().parents[1]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path, help='VID00001.zip.001, original VID00001.MP4, or COPS-restored.mp4')
    cli.add_argument('--rom', type=Path, default=ROOT / 'COPS.sfc')
    cli.add_argument('--output', type=Path, default=ROOT / 'distribution')
    cli.add_argument('--workers', type=int, default=5)
    args = cli.parse_args()
    if args.workers < 1:
        cli.error('--workers must be positive')
    if not args.source.is_file():
        cli.error('Capture not found; use your own matching COPS recording.')
    if not args.rom.is_file():
        cli.error('Download COPS.sfc from the ROM release and place it next to ConvertMedia.cmd.')
    if args.output.exists():
        cli.error('Output already exists; use a fresh folder with --output to protect your previous game.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    plan = ROOT / 'prebuilt' / 'levels.json'
    with tempfile.TemporaryDirectory(prefix='.cops-', dir=args.output.parent) as tmp:
        tmp = Path(tmp)
        video = args.source.resolve()
        # The restoration tool verifies the original mixed recording;
        # convert.build independently checks the restored video SHA-256.
        if video.suffix.lower() == '.001' or video.stat().st_size != 290228676:
            restored = tmp / 'COPS-restored.mp4'
            restore(video, restored)
            video = restored
        stage = tmp / 'game'
        build(video, stage, plan, args.workers)
        shutil.copy2(args.rom, stage / 'COPS.sfc')
        check(stage, plan)
        stage.rename(args.output)
    print('Copy the contents of', args.output, 'to your MSU-1 game folder.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(f'Conversion failed: {exc}') from exc
