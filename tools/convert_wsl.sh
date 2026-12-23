#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
exec python3 tools/convert_media.py "$COPS_SOURCE"
