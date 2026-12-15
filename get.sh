#!/usr/bin/env bash
# One-line installer for the Proxmark5 Cardputer app.
#
#   curl -fsSL https://raw.githubusercontent.com/K9MKE/proxmark-cardputer-zero/main/get.sh | sudo bash
#
# Downloads the prebuilt .deb from the public repo and installs it with apt, so
# "Proxmark5" shows up in the launcher as a graphical app. No git clone needed.
set -euo pipefail

REPO="K9MKE/proxmark-cardputer-zero"
VERSION="${PM5APP_VERSION:-0.5.0}"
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

echo "Installing the app…"
# apt resolves the python3-pygame/numpy/evdev dependencies automatically.
apt-get update -qq || true
apt install -y "$TMP/$DEB"

# --- proxmark3 client (required to talk to real hardware) -----------------
# The .deb only *recommends* the client; without it the app can only simulate.
# Install the prebuilt arm64 client (no compiling) so USB/BT/WiFi actually work.
PM3_PREBUILT_URL="${PM3_PREBUILT_URL:-https://github.com/${REPO}/releases/download/pm3-prebuilt/pm3-client-arm64-bookworm.tar.gz}"
PM3_RUNTIME="libreadline8 liblz4-1 libbz2-1.0 zlib1g libssl3 libgd3 libbluetooth3"

if command -v pm3 >/dev/null 2>&1 || command -v proxmark3 >/dev/null 2>&1; then
    echo "proxmark3 client already present."
else
    echo "Installing the prebuilt proxmark3 client (no compile)…"
    if curl -fSL --retry 2 -o "$TMP/pm3.tgz" "$PM3_PREBUILT_URL"; then
        apt-get install -y --no-install-recommends $PM3_RUNTIME || true
        tar xzf "$TMP/pm3.tgz" -C /
        ldconfig || true
        if command -v pm3 >/dev/null 2>&1; then
            echo "✓ proxmark3 client installed."
        else
            echo "! client archive unpacked but 'pm3' not on PATH — check /usr/local/bin."
        fi
    else
        echo "! Could not fetch the prebuilt client."
        echo "  The app will run but can only simulate until the client is installed."
        echo "  Build it with: git clone https://github.com/RfidResearchGroup/proxmark3"
        echo "  then 'cd proxmark3 && make client' (PLATFORM=PM5)."
    fi
fi

echo
echo "Done. 'Proxmark5' is in your launcher as a graphical app."
echo "Reboot once (adds you to the needed groups and lets the launcher rescan)."
