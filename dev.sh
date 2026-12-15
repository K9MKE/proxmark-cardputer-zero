#!/usr/bin/env bash
# Developer mode: forces the built-in simulator so you can explore the full
# GUI on a desktop with no Proxmark attached.
set -euo pipefail
cd "$(dirname "$0")"
export PM5APP_MOCK=1
PY="./.venv/bin/python"; [ -x "$PY" ] || PY="$(command -v python3)"
exec "$PY" -m pm5app "$@"
