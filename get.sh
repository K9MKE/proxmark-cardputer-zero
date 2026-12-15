#!/usr/bin/env bash
# One-line installer for the Proxmark5 Cardputer app.
#
#   curl -fsSL https://raw.githubusercontent.com/K9MKE/proxmark-cardputer-zero/main/get.sh | sudo bash
#
# Downloads the prebuilt .deb from the public repo and installs it with apt, so
# "Proxmark5" shows up in the launcher as a graphical app. No git clone needed.
set -euo pipefail

REPO="K9MKE/proxmark-cardputer-zero"
VERSION="${PM5APP_VERSION:-0.2.0}"
DEB="pm5app_${VERSION}_all.deb"
URL="https://raw.githubusercontent.com/${REPO}/main/release/${DEB}"

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run with sudo:  curl -fsSL .../get.sh | sudo bash" >&2
    exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "Downloading ${DEB}…"
curl -fsSL -o "$TMP/$DEB" "$URL"

echo "Installing…"
# apt resolves the python3-pygame/numpy/evdev dependencies automatically.
apt-get update -qq || true
apt install -y "$TMP/$DEB"

echo
echo "Done. 'Proxmark5' is now in your launcher as a graphical app."
echo "If you don't see it yet, reboot once so the launcher rescans."
