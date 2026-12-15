#!/usr/bin/env bash
# Build a .deb for pm5app — the documented way apps register in the Cardputer
# Zero launcher (APPLaunch / Ground0 read the shared app list, and `apt install
# ./pkg.deb` drops a .desktop there). Pure-Python app, so Architecture: all.
#
# Usage:  packaging/build-deb.sh [version]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VER="${1:-0.5.4}"
PKG="pm5app"
OUT="$ROOT/dist"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$OUT"

# --- file layout ----------------------------------------------------------
# App code under /usr/share/pm5app ; launcher in /usr/bin ; launcher entry +
# icon under /usr/share/APPLaunch (APPLaunch resolves Icon relative to there).
install -d "$STAGE/usr/share/pm5app"
cp -r "$ROOT/pm5app" "$STAGE/usr/share/pm5app/"
find "$STAGE/usr/share/pm5app" -name '__pycache__' -type d -prune -exec rm -rf {} +
# Stamp the packaged __version__ to exactly match the .deb version, so the
# version the app logs/shows can never drift from the build the user installed.
sed -i "s/^__version__ = .*/__version__ = \"$VER\"/" \
    "$STAGE/usr/share/pm5app/pm5app/__init__.py"

install -d "$STAGE/usr/bin"
cat > "$STAGE/usr/bin/pm5app" <<'EOF'
#!/usr/bin/env bash
# pm5app graphical launcher (installed by the .deb).
export PYTHONPATH="/usr/share/pm5app:${PYTHONPATH:-}"
exec python3 -m pm5app "$@"
EOF
chmod 0755 "$STAGE/usr/bin/pm5app"

install -d "$STAGE/usr/share/APPLaunch/applications"
install -d "$STAGE/usr/share/APPLaunch/icons"
install -m 0644 "$ROOT/assets/icon.png" "$STAGE/usr/share/APPLaunch/icons/pm5app.png"

cat > "$STAGE/usr/share/APPLaunch/applications/pm5app.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Proxmark5
GenericName=RFID Toolkit
Comment=Proxmark 3/5 RFID read, clone, emulate and assess
Exec=/usr/bin/pm5app
Icon=icons/pm5app.png
Terminal=false
Categories=Utility;System;Security;
Keywords=rfid;nfc;proxmark;mifare;clone;
X-Ground0-Radio=none
X-Ground0-WifiAdapter=idle
EOF
# Standard location too, for completeness.
install -d "$STAGE/usr/share/applications"
install -m 0644 "$STAGE/usr/share/APPLaunch/applications/pm5app.desktop" \
    "$STAGE/usr/share/applications/pm5app.desktop"

# --- udev rule for the Proxmark serial device -----------------------------
install -d "$STAGE/etc/udev/rules.d"
cat > "$STAGE/etc/udev/rules.d/77-proxmark.rules" <<'EOF'
# Proxmark3/Proxmark5 (RRG/Iceman). Tell ModemManager to leave the CDC-ACM
# port alone — otherwise it probes a freshly-plugged Proxmark and resets it,
# which shows up as "ttyACM0 ... USB disconnect" a few seconds after plug-in.
SUBSYSTEM=="usb", ATTRS{idVendor}=="9ac4", ATTRS{idProduct}=="4b8f", MODE="0666", ENV{ID_MM_DEVICE_IGNORE}="1"
SUBSYSTEM=="tty", ATTRS{idVendor}=="9ac4", ATTRS{idProduct}=="4b8f", MODE="0666", GROUP="dialout", ENV{ID_MM_DEVICE_IGNORE}="1", ENV{ID_MM_PORT_IGNORE}="1"
# Proxmark bootloader (DFU) mode.
SUBSYSTEM=="usb", ATTRS{idVendor}=="9ac4", ATTRS{idProduct}=="4b8e", MODE="0666", ENV{ID_MM_DEVICE_IGNORE}="1"
# Legacy VID/PID kept for older units.
SUBSYSTEM=="tty", ATTRS{idVendor}=="2d2d", ATTRS{idProduct}=="504d", MODE="0666", GROUP="dialout", ENV{ID_MM_DEVICE_IGNORE}="1", ENV{ID_MM_PORT_IGNORE}="1"
EOF

# --- sudoers: let the app free the BT controller (P4wnP1/bluealsa grab it) ---
# Narrowly scoped to just these systemctl calls so pressing "BT" in the app can
# release the radio without a password prompt. Mode 0440, validated by postinst.
install -d -m 0755 "$STAGE/etc/sudoers.d"
cat > "$STAGE/etc/sudoers.d/pm5app" <<'EOF'
# Installed by pm5app. Allows the Proxmark app to free the Bluetooth controller.
ALL ALL=(root) NOPASSWD: /usr/bin/systemctl stop P4wnP1.service
ALL ALL=(root) NOPASSWD: /usr/bin/systemctl start P4wnP1.service
ALL ALL=(root) NOPASSWD: /usr/bin/systemctl stop bluealsa.service
ALL ALL=(root) NOPASSWD: /usr/bin/systemctl stop bluealsa-aplay.service
ALL ALL=(root) NOPASSWD: /usr/bin/systemctl restart bluetooth
EOF
chmod 0440 "$STAGE/etc/sudoers.d/pm5app"

# --- control + maintainer scripts -----------------------------------------
install -d "$STAGE/DEBIAN"
SIZE=$(du -sk "$STAGE/usr" | cut -f1)
cat > "$STAGE/DEBIAN/control" <<EOF
Package: $PKG
Version: $VER
Section: utils
Priority: optional
Architecture: all
Depends: python3, python3-pygame, python3-numpy, python3-evdev
Recommends: proxmark3, bluez
Installed-Size: $SIZE
Maintainer: pm5app
Description: Graphical Proxmark 3/5 GUI for the M5Stack Cardputer Zero
 A full graphical RFID toolkit (LF/HF read, clone, emulate, MIFARE key
 recovery, card security assessment, tag database, sniffing) that drives the
 official proxmark3 client. Draws to the LCD framebuffer; controls mapped to
 the Cardputer keyboard. Appears in the APPLaunch/Ground0 menu.
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
# Let human users reach the framebuffer (video), keyboard (input), the
# Proxmark serial device (dialout) and Bluetooth (bluetooth, for BlueShark/BWM).
for u in $(getent passwd | awk -F: '$3>=1000 && $3<65534 {print $1}'); do
    usermod -aG video,input,dialout,bluetooth "$u" 2>/dev/null || true
done
# ModemManager hijacks a freshly-plugged Proxmark's CDC-ACM port and resets it
# (enumerate-then-disconnect). The udev rule tells MM to ignore it, but masking
# MM outright is the reliable fix on a headless RFID box that doesn't use modems.
if command -v systemctl >/dev/null 2>&1; then
    systemctl disable --now ModemManager 2>/dev/null || true
    systemctl mask ModemManager 2>/dev/null || true
fi
# Validate our sudoers drop-in; remove it if invalid so sudo is never broken.
if [ -f /etc/sudoers.d/pm5app ]; then
    if command -v visudo >/dev/null 2>&1 && ! visudo -cf /etc/sudoers.d/pm5app >/dev/null 2>&1; then
        echo "pm5app: sudoers drop-in failed validation, removing it." >&2
        rm -f /etc/sudoers.d/pm5app
    fi
fi
# Apply the new udev rule now, without a reboot.
udevadm control --reload-rules 2>/dev/null || true
udevadm trigger 2>/dev/null || true
# Ask APPLaunch to pick up the new entry (best effort; it also rescans/relaunch).
for u in $(getent passwd | awk -F: '$3>=1000 && $3<65534 {print $1}'); do
    uid=$(id -u "$u" 2>/dev/null) || continue
    sudo -u "$u" XDG_RUNTIME_DIR="/run/user/$uid" \
        systemctl --user restart APPLaunch.service 2>/dev/null || true
done
echo "pm5app installed. If 'Proxmark5' is not on the menu yet, restart the"
echo "launcher (or reboot). For live RFID, also install the proxmark3 client."
exit 0
EOF
chmod 0755 "$STAGE/DEBIAN/postinst"

# --- build ----------------------------------------------------------------
DEB="$OUT/${PKG}_${VER}_all.deb"
# Force xz compression (-Zxz). The build host's dpkg-deb defaults to zstd, and
# some target apt/dpkg setups (incl. the Cardputer's) reject zstd .debs with
# "Unsupported file ... given on commandline". xz is universally supported.
dpkg-deb -Zxz --build --root-owner-group "$STAGE" "$DEB" >/dev/null
echo "Built: $DEB"
dpkg-deb -I "$DEB" | sed -n '1,15p'
echo "--- contents ---"
dpkg-deb -c "$DEB" | awk '{print $6}' | grep -vE '/$' | head -40
