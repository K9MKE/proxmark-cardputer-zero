#!/usr/bin/env bash
# One-line installer for the Proxmark5 Cardputer app.
#
#   curl -fsSL https://raw.githubusercontent.com/K9MKE/proxmark-cardputer-zero/main/get.sh | sudo bash
#
# Downloads the prebuilt .deb from the public repo and installs it with apt, so
# "Proxmark5" shows up in the launcher as a graphical app. No git clone needed.
set -euo pipefail

REPO="K9MKE/proxmark-cardputer-zero"
VERSION="${PM5APP_VERSION:-0.5.8}"
DEB="pm5app_${VERSION}_all.deb"
URL="https://raw.githubusercontent.com/${REPO}/main/release/${DEB}"

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run with sudo:  curl -fsSL .../get.sh | sudo bash" >&2
    exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# If the app is still running, the new files land on disk but the live process
# keeps the OLD code in memory — the #1 reason an update "doesn't take". Warn.
if pgrep -f "pm5app" >/dev/null 2>&1; then
    echo "! The Proxmark5 app appears to be running."
    echo "  Close it fully before/after this update so the new code loads."
fi

echo "Downloading ${DEB}…"
curl -fsSL -o "$TMP/$DEB" "$URL"

# Verify we got a real Debian package (an 'ar' archive starting with "!<arch>"),
# not a 404/HTML page, a Git LFS pointer, or a truncated download.
if ! head -c 8 "$TMP/$DEB" | grep -q '^!<arch>'; then
    echo "! Downloaded file is not a valid .deb ($(wc -c <"$TMP/$DEB") bytes):" >&2
    head -c 100 "$TMP/$DEB" | tr -d '\0' >&2; echo >&2
    echo "  URL: $URL" >&2
    exit 1
fi
if ! dpkg-deb --info "$TMP/$DEB" >/dev/null 2>&1; then
    echo "! The .deb failed dpkg-deb --info (corrupt/unsupported). Aborting." >&2
    exit 1
fi

echo "Installing pm5app ${VERSION}…"
# Install the local .deb with dpkg (the canonical path for a local file — it
# avoids apt's "Unsupported file on commandline" quirk), then let apt resolve
# the python3-pygame/numpy/evdev dependencies.
apt-get update -qq || true
dpkg -i "$TMP/$DEB" || apt-get -f install -y
# Make sure deps are satisfied even if dpkg succeeded.
apt-get -f install -y || true

# Clear any stale compiled bytecode so Python can't run an old .pyc.
rm -rf /usr/share/pm5app/pm5app/__pycache__ \
       /usr/share/pm5app/pm5app/*/__pycache__ \
       /usr/share/pm5app/pm5app/*/*/__pycache__ 2>/dev/null || true

INSTALLED="$(dpkg-query -W -f='${Version}' pm5app 2>/dev/null || echo '?')"
echo "✓ Installed pm5app version: ${INSTALLED}"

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
echo "IMPORTANT: fully QUIT and relaunch the app so the new code loads"
echo "(or reboot). Settings shows the running version (v${VERSION}) top-right."
