#!/usr/bin/env bash
# Install pm5app on an M5Stack Cardputer Zero (Raspberry Pi CM0, Linux).
#
# Installs the proxmark3 client (if missing), this app and its dependency,
# and a launcher so it can run on the console display at boot.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
echo "== pm5app installer =="

# --- 1. system deps -------------------------------------------------------
if ! command -v python3 >/dev/null; then
    echo "Installing python3..."
    sudo apt-get update && sudo apt-get install -y python3 python3-pip
fi

# --- 2. proxmark3 client --------------------------------------------------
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

# --- 3. python deps + app -------------------------------------------------
echo "Installing Python dependency (textual)..."
pip3 install --user -r "$HERE/requirements.txt"

# --- 4. udev rule so a non-root user can reach the Proxmark ---------------
RULE=/etc/udev/rules.d/77-proxmark.rules
if [ ! -f "$RULE" ]; then
    echo "Adding udev rule for the Proxmark serial device..."
    echo 'SUBSYSTEM=="tty", ATTRS{idVendor}=="9ac4", MODE="0660", GROUP="dialout"' \
        | sudo tee "$RULE" >/dev/null
    sudo udevadm control --reload-rules || true
    sudo usermod -aG dialout "$USER" || true
fi

# --- 5. launcher ----------------------------------------------------------
cat > "$HERE/pm5app-launch" <<EOF
#!/usr/bin/env bash
cd "$HERE"
exec python3 -m pm5app
EOF
chmod +x "$HERE/pm5app-launch"

echo
echo "Done. Launch with:  $HERE/run.sh"
echo "Try the GUI without hardware:  $HERE/dev.sh"
echo "To start at boot, see systemd/pm5app.service."
