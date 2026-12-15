#!/usr/bin/env bash
# Run on the Cardputer Zero (or any Linux box with a Proxmark attached).
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -m pm5app "$@"
