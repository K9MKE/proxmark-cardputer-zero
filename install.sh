#!/usr/bin/env bash
# Install pm5app on an M5Stack Cardputer Zero (Raspberry Pi CM0, Linux).
#
# Works with BOTH the stock firmware (APPLaunch launcher) and Ground0 — they
# share the same app list at /usr/share/APPLaunch/applications/*.desktop, so a
# single .desktop entry makes the app appear in either launcher.
#
# Installs a self-contained virtualenv (Raspberry Pi OS is "externally managed",
# so a plain `pip install` is blocked), the launcher, icon and desktop entry.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
echo "== pm5app installer =="
echo "App dir: $HERE"

SUDO=""
if [ "$(id -u)" -ne 0 ]; then SUDO="sudo"; fi

# --- 1. system deps -------------------------------------------------------
need_apt=0
for pkg in python3 python3-venv; do
    dpkg -s "$pkg" >/dev/null 2>&1 || need_apt=1
done
if [ "$need_apt" -eq 1 ]; then
    echo "Installing python3 / python3-venv…"
    $SUDO apt-get update && $SUDO apt-get install -y python3 python3-venv
fi

# --- 2. virtualenv + dependency ------------------------------------------
if [ ! -x "$HERE/.venv/bin/python" ]; then
    echo "Creating virtualenv (.venv)…"
    python3 -m venv "$HERE/.venv"
fi
echo "Installing Python dependency (textual) into the venv…"
"$HERE/.venv/bin/pip" install --upgrade pip -q
"$HERE/.venv/bin/pip" install -q -r "$HERE/requirements.txt"

# --- 3. proxmark3 client --------------------------------------------------
if ! command -v pm3 >/dev/null && ! command -v proxmark3 >/dev/null; then
    cat <<'MSG'

NOTE: the proxmark3 client (pm3) was not found.
Build it once for the Proxmark5 with:

  sudo apt-get install -y git build-essential libreadline-dev \
       libpcsclite-dev libssl-dev libgd-dev pkg-config libnfc-dev
  git clone https://github.com/RfidResearchGroup/proxmark3.git
  cd proxmark3
  echo "PLATFORM=PM5" > Makefile.platform     # <-- Proxmark5 target
  make clean && make -j"$(nproc)"
  sudo make install

The app runs in SIMULATOR mode until pm3 and a device are present.
MSG
fi

# --- 4. udev rule so a non-root user can reach the Proxmark ---------------
RULE=/etc/udev/rules.d/77-proxmark.rules
if [ ! -f "$RULE" ]; then
    echo "Adding udev rule for the Proxmark serial device…"
    echo 'SUBSYSTEM=="tty", ATTRS{idVendor}=="9ac4", MODE="0660", GROUP="dialout"' \
        | $SUDO tee "$RULE" >/dev/null
    $SUDO udevadm control --reload-rules || true
    $SUDO usermod -aG dialout "$USER" || true
fi

# --- 5. launcher binary ---------------------------------------------------
echo "Installing launcher → /usr/local/bin/pm5app-launch"
sed "s#@APPDIR@#$HERE#g" "$HERE/packaging/pm5app-launch.in" > /tmp/pm5app-launch
$SUDO install -m 0755 /tmp/pm5app-launch /usr/local/bin/pm5app-launch
rm -f /tmp/pm5app-launch

# --- 6. icon + desktop entry (shared launcher list) -----------------------
# The shared app list read by APPLaunch, the community launchers AND Ground0.
APPLAUNCH_DIR=/usr/share/APPLaunch/applications
FALLBACK_DIR=/usr/share/applications
ICON_DIR=/usr/share/icons/hicolor/64x64/apps

$SUDO install -d "$ICON_DIR"
$SUDO install -m 0644 "$HERE/assets/icon.png" "$ICON_DIR/pm5app.png"

installed_desktop=0
if [ -d "$APPLAUNCH_DIR" ]; then
    echo "Registering app in the launcher list ($APPLAUNCH_DIR)…"
    $SUDO install -m 0644 "$HERE/packaging/pm5app.desktop" "$APPLAUNCH_DIR/pm5app.desktop"
    installed_desktop=1
fi
# Also install to the standard location (harmless; covers desktop/other launchers).
$SUDO install -d "$FALLBACK_DIR"
$SUDO install -m 0644 "$HERE/packaging/pm5app.desktop" "$FALLBACK_DIR/pm5app.desktop"
command -v update-desktop-database >/dev/null && $SUDO update-desktop-database "$FALLBACK_DIR" || true

# Ground0 simulator / custom app dir, if set in the environment.
if [ -n "${GROUND0_APPS_DIR:-}" ]; then
    install -d "$GROUND0_APPS_DIR"
    install -m 0644 "$HERE/packaging/pm5app.desktop" "$GROUND0_APPS_DIR/pm5app.desktop"
    echo "Also installed to GROUND0_APPS_DIR=$GROUND0_APPS_DIR"
fi

echo
echo "Done."
if [ "$installed_desktop" -eq 1 ]; then
    echo "• 'Proxmark5' now appears in your launcher (stock APPLaunch or Ground0)."
    echo "  It's a terminal app, so it shows a >_ mark and opens in the CLI."
else
    echo "• APPLaunch dir not found — launch manually (see below)."
fi
echo "• From a terminal:        pm5app-launch"
echo "• Or:                     $HERE/run.sh"
echo "• GUI without hardware:   $HERE/dev.sh"
