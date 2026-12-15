#!/usr/bin/env bash
# Run on the Cardputer Zero (or any Linux box with a Proxmark attached).
set -euo pipefail
cd "$(dirname "$0")"
# Prefer the venv created by install.sh; fall back to system python.
PY="./.venv/bin/python"; [ -x "$PY" ] || PY="$(command -v python3)"
exec "$PY" -m pm5app "$@"
