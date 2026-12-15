#!/usr/bin/env bash
# Developer mode: forces the built-in simulator so you can explore the full
# GUI on a desktop with no Proxmark attached.
set -euo pipefail
cd "$(dirname "$0")"
export PM5APP_MOCK=1
exec python3 -m pm5app "$@"
