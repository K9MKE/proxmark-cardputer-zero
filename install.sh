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

# --- 1. GUI runtime deps (prebuilt from apt — NO compiling) ---------------
# pygame (SDL), numpy and evdev as Debian packages avoid building C extensions
# on the slow CM0. python3-pygame draws the UI, python3-evdev reads the keyboard.
GUI_DEPS="python3 python3-venv python3-pygame python3-numpy python3-evdev"
if command -v apt-get >/dev/null; then
    missing=0
    for pkg in $GUI_DEPS; do dpkg -s "$pkg" >/dev/null 2>&1 || missing=1; done
    if [ "$missing" -eq 1 ]; then
        echo "Installing GUI runtime (pygame/numpy/evdev) from apt…"
        $SUDO apt-get update && $SUDO apt-get install -y --no-install-recommends $GUI_DEPS
    fi
fi

# --- 2. virtualenv (sees the apt-installed modules, no on-device compile) --
if [ ! -x "$HERE/.venv/bin/python" ]; then
    echo "Creating virtualenv (.venv, with system packages)…"
    python3 -m venv --system-site-packages "$HERE/.venv"
fi
# Only fill gaps (e.g. on non-Debian hosts); apt already provided them above.
if ! "$HERE/.venv/bin/python" -c "import pygame, numpy, evdev" 2>/dev/null; then
    echo "Installing GUI deps into the venv via pip…"
    "$HERE/.venv/bin/pip" install --upgrade pip -q
    "$HERE/.venv/bin/pip" install -q -r "$HERE/requirements.txt"
fi

# The app writes to the framebuffer (/dev/fb0) and reads the keyboard
# (/dev/input/*). Make sure the user can reach both without root.
$SUDO usermod -aG video,input,tty "$USER" 2>/dev/null || true

# --- 3. proxmark3 client --------------------------------------------------
# Official RRG/Iceman build dependencies (Debian/Ubuntu/Raspberry Pi OS).
PM3_DEPS="git ca-certificates build-essential pkg-config libreadline-dev \
gcc-arm-none-eabi libnewlib-dev qt6-base-dev libbz2-dev liblz4-dev zlib1g-dev \
libbluetooth-dev libpython3-dev libssl-dev libgd-dev"
# Runtime-only libs the prebuilt client needs (no compilers, fast to install).
PM3_RUNTIME="libreadline8 liblz4-1 libbz2-1.0 zlib1g libssl3 libgd3 libbluetooth3"
# Where to fetch the prebuilt arm64 client from (built by .github/workflows/build-pm3.yml).
: "${PM3_PREBUILT_URL:=https://github.com/K9MKE/proxmark-cardputer-zero/releases/download/pm3-prebuilt/pm3-client-arm64-bookworm.tar.gz}"

# Try to install a ready-made pm3 client with no compiling. Returns 0 on success.
fast_install_pm3() {
    [ "${PM3_SOURCE:-0}" = "1" ] && return 1    # user forced a source build
    command -v curl >/dev/null || return 1
    echo "Fetching prebuilt pm3 client (no compile): $PM3_PREBUILT_URL"
    if ! curl -fSL --retry 2 -o /tmp/pm3-prebuilt.tgz "$PM3_PREBUILT_URL"; then
        echo "Prebuilt not reachable (private repo without a token, or not built yet)."
        return 1
    fi
    echo "Installing runtime libraries…"
    command -v apt-get >/dev/null && { $SUDO apt-get update -qq; \
        $SUDO apt-get install -y --no-install-recommends $PM3_RUNTIME; }
    $SUDO tar xzf /tmp/pm3-prebuilt.tgz -C /
    rm -f /tmp/pm3-prebuilt.tgz
    $SUDO ldconfig || true
    command -v pm3 >/dev/null
}

if ! command -v pm3 >/dev/null && ! command -v proxmark3 >/dev/null; then
    if fast_install_pm3; then
        echo "✓ Prebuilt pm3 client installed — no compile needed."
    else
    if command -v apt-get >/dev/null; then
        echo "Falling back to source build. Installing build dependencies…"
        $SUDO apt-get update
        # --no-install-recommends keeps it lean; matches the official docs.
        $SUDO apt-get install -y --no-install-recommends $PM3_DEPS
    fi
    cat <<'MSG'

Build deps are installed. Now build the client for the Proxmark5:

  git clone https://github.com/RfidResearchGroup/proxmark3.git
  cd proxmark3
  echo "PLATFORM=PM5" > Makefile.platform     # <-- Proxmark5 target
  make clean && make -j"$(nproc)"
  sudo make install

Tip: if you only need the client on the Cardputer (firmware flashed elsewhere),
`make clean && make client -j"$(nproc)"` is faster and skips the ARM toolchain.

The app runs in SIMULATOR mode until pm3 and a device are present.
MSG
    fi
fi

# --- 4. udev rule + ModemManager, so the Proxmark stays connected ----------
# A freshly-plugged Proxmark enumerates as ttyACM0 then disconnects after a few
# seconds when ModemManager probes it. Tell MM to ignore the device, and mask MM.
RULE=/etc/udev/rules.d/77-proxmark.rules
echo "Installing Proxmark udev rule (ModemManager-safe)…"
$SUDO tee "$RULE" >/dev/null <<'RULEEOF'
SUBSYSTEM=="usb", ATTRS{idVendor}=="9ac4", ATTRS{idProduct}=="4b8f", MODE="0666", ENV{ID_MM_DEVICE_IGNORE}="1"
SUBSYSTEM=="tty", ATTRS{idVendor}=="9ac4", ATTRS{idProduct}=="4b8f", MODE="0666", GROUP="dialout", ENV{ID_MM_DEVICE_IGNORE}="1", ENV{ID_MM_PORT_IGNORE}="1"
SUBSYSTEM=="usb", ATTRS{idVendor}=="9ac4", ATTRS{idProduct}=="4b8e", MODE="0666", ENV{ID_MM_DEVICE_IGNORE}="1"
SUBSYSTEM=="tty", ATTRS{idVendor}=="2d2d", ATTRS{idProduct}=="504d", MODE="0666", GROUP="dialout", ENV{ID_MM_DEVICE_IGNORE}="1", ENV{ID_MM_PORT_IGNORE}="1"
RULEEOF
$SUDO udevadm control --reload-rules || true
$SUDO udevadm trigger || true
$SUDO usermod -aG dialout "$USER" || true
# Mask ModemManager — not needed on a headless RFID box and it steals the port.
$SUDO systemctl disable --now ModemManager 2>/dev/null || true
$SUDO systemctl mask ModemManager 2>/dev/null || true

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

# APPLaunch resolves Icon= RELATIVE to /usr/share/APPLaunch/, so the icon has
# to live there too (not only in the XDG hicolor theme above).
APPLAUNCH_ICON_DIR=/usr/share/APPLaunch/icons

installed_desktop=0
if [ -d "$APPLAUNCH_DIR" ]; then
    echo "Registering app in the launcher list ($APPLAUNCH_DIR)…"
    $SUDO install -d "$APPLAUNCH_ICON_DIR"
    $SUDO install -m 0644 "$HERE/assets/icon.png" "$APPLAUNCH_ICON_DIR/pm5app.png"
    $SUDO install -m 0644 "$HERE/packaging/pm5app.desktop" "$APPLAUNCH_DIR/pm5app.desktop"
    installed_desktop=1
    # APPLaunch runs as a per-user service and caches the app list at start,
    # so restart it to pick up the new entry (ignore errors if it isn't running).
    systemctl --user restart APPLaunch.service 2>/dev/null || true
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
    echo "  It's a full graphical app — it opens straight to the GUI, no >_ terminal mark."
    echo "  If you don't see it, log out/in (or reboot) to restart the launcher."
else
    echo "• APPLaunch dir not found — launch manually (see below)."
fi
echo "• From a terminal:        pm5app-launch"
echo "• Or:                     $HERE/run.sh"
echo "• GUI without hardware:   $HERE/dev.sh"
