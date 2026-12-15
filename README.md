# pm5app — Proxmark GUI for the M5Stack Cardputer Zero

A full-featured **graphical** front-end for the **Proxmark 3 / Proxmark 5**,
built for the **M5Stack Cardputer Zero** (Raspberry Pi CM0, Linux, 320×170
screen, 46-key keyboard). Inspired by the Chameleon iOS app's slot-based UX.

It's a real graphic interface — a colour-coded tile dashboard, difficulty meters,
selectable lists and on-screen text entry — drawn straight to the LCD
framebuffer, with controls built around the Cardputer's physical keyboard. It
talks to real Proxmark hardware (USB / Bluetooth / WiFi); a simulator is
available but opt-in.

RFID cloning is first-class (LF + HF: read → save → clone → emulate), with the
rest of the Proxmark's power — MIFARE key recovery, card security assessment,
sniffing, tag database, tuning and a raw console — a keypress away.

![Graphical GUI](assets/gui_graphical.png)

## How it works

The Cardputer Zero is a full ARM64 Linux computer with a USB-A host port. The
Proxmark5 runs the **same official `proxmark3` client** as the Proxmark3 (built
with `PLATFORM=PM5`) and enumerates as a USB serial device. So:

```
Cardputer Zero (Linux)  ──USB-A──►  Proxmark 5
      │
      └─ pm5app  ──spawns/pipes──►  pm3 (official client)  ──RF──►  tags
```

We **do not reimplement the RF protocol** — that would be fragile and unsafe.
`pm5app` drives the battle-tested client and wraps it in a GUI built for the
tiny screen. All command strings live in [`pm5app/pm3/commands.py`](pm5app/pm3/commands.py)
so the command surface is auditable.

### Graphics & input

The UI is drawn with **pygame** (software rendering) and blitted directly to the
Linux **framebuffer** (`/dev/fb0`) — no X, DRM/GBM or mesa needed, which keeps
the dependency footprint tiny on the CM0. Keyboard input is read from the
Cardputer's **evdev** device and mapped to the device's physical keys (see
[Controls](#controls)). It talks to real hardware by default; the built-in
**simulator** is opt-in with `PM5APP_MOCK=1` for development and demos.

## Controls (Cardputer keyboard)

The Cardputer Zero has **no dedicated arrow keys**, so navigation uses the
standard Cardputer letter d-pad:

| Key | Action |
|-----|--------|
| **F / X / Z / C** | Up / Down / Left / Right |
| **Enter** | Select / run the highlighted action |
| **Esc** | Back (hold Esc = Home, handled by the OS) |
| **1–9** | Jump straight to a menu item |
| **Backspace** | Delete (in text fields) |

Real arrow keys and a USB keyboard work too. In text fields the letters type
normally and **Fn + F/X/Z/C** moves the cursor.

## Features

| Area | What you can do |
|------|-----------------|
| **LF 125 kHz** | Auto-identify (EM410x, HID Prox, Indala, AWID, ioProx, Paradox, T5577), read, save, clone to T5577, emulate |
| **HF 13.56 MHz** | Identify & read MIFARE Classic / Ultralight / DESFire / iCLASS / NTAG, save, clone to magic cards, emulate |
| **MIFARE attacks** | `autopwn` (nested + hardnested + darkside + dictionary), key recovery, full dump, save-for-clone |
| **Security Assessment** | Classify any card and rate **how hard it is to clone and to crack** on a 1–5 meter, with the crypto, writable carrier, known attacks and a verdict — refined from live card details (e.g. recovered keys) |
| **Tag Database** | Chameleon-style saved "slots": name, favorite, clone, emulate, delete, JSON import/export |
| **Connectivity** | **USB, Bluetooth and WiFi/network** — autodetect USB, scan/enter a BlueShark MAC, or connect to a remote Proxmark over TCP |
| **Wiegand calculator** | Encode/decode HID H10301 26-bit (FC + CN ↔ hex) with parity check and a ready-to-run clone command |
| **NDEF / NFC** | Read NDEF records (URLs, text) and detect magic/gen cards |
| **Sniff / Trace** | LF & HF capture, trace decode |
| **Antenna Tune** | `hw tune` with LF/HF voltage bars + firmware/platform info |
| **Raw Console** | Any `pm3` command with history |
| **Settings** | Confirm-before-write safety toggles, backend info |

## Connectivity

| Transport | How it connects | Port string handed to `pm3` |
|-----------|-----------------|------------------------------|
| **USB** | Autodetects the Proxmark on the Cardputer's USB-A host port (set the **USB Switch to HOST** so the internal hub enumerates) | `/dev/ttyACM0` (or `/dev/ttyUSB0`) |
| **Bluetooth** | Proxmark **BlueShark** add-on — scan with `bluetoothctl` or type the MAC | `bt:AA:BB:CC:DD:EE:FF` (or a bound `/dev/rfcomm0`) |
| **WiFi / network** | A remote Proxmark bridged over the network (via `ser2net`/`socat`, or a wireless serial module) | `tcp:host:port` |

The Cardputer Zero's own WiFi/BT handle the wireless link; the Proxmark5's
optional wireless module is still unsupported by its firmware, so Bluetooth uses
the proven BlueShark path and WiFi uses a network serial bridge.

## Databases & libraries

- **Dependencies:** `pygame` (rendering), `numpy` (framebuffer conversion) and
  `evdev` (keyboard) — all installed from apt as prebuilt packages on the
  Cardputer, so there's no compiling. Everything else is standard library.
- **Key dictionaries:** MIFARE Classic / iCLASS default-key dictionaries ship
  with the `proxmark3` client (`mfc_default_keys.dic`, etc.) and are used by
  `autopwn`/`chk`. No separate download needed.
- **Card security database:** a curated, auditable table in
  [`pm5app/pm3/classify.py`](pm5app/pm3/classify.py) powers the Security
  Assessment screen (crypto, clone/crack ratings, attacks, references).
- **Wiegand formats:** implemented in [`pm5app/pm3/wiegand.py`](pm5app/pm3/wiegand.py)
  (H10301 26-bit today; easy to extend to 35/37-bit).
- **Tag database:** your saved cards live in a JSON file with atomic writes,
  importable/exportable between devices.

## Firmware compatibility (stock & Ground0)

Runs on the **stock Cardputer Zero firmware** (APPLaunch launcher) **and
[Ground0](https://github.com/Irak4t0n/Ground0)** — both are LVGL launchers on
Raspberry Pi OS that read the **same app list**, so one `.desktop` entry covers
both. The installer:

- registers the app in `/usr/share/APPLaunch/applications/` (shared by APPLaunch,
  Ground0 and the community launchers) with an icon, so **Proxmark5** shows up on
  the HOME screen of either;
- declares it as a **graphical** app (`Terminal=false`) — it draws straight to
  the LCD framebuffer, so it takes over the screen like the native LVGL apps;
- installs the GUI runtime (`pygame`/`numpy`/`evdev`) from **apt** (prebuilt, no
  compiling) and adds you to the `video`/`input` groups so it can reach the
  framebuffer and keyboard without root;
- adds Ground0 hints (`X-Ground0-Radio=none`, `X-Ground0-WifiAdapter=idle`),
  which the stock launcher simply ignores.

No changes are needed when switching between stock and Ground0 — re-run
`install.sh` after a firmware/launcher change if the entry disappears (a system
update can re-enable the stock launcher).

## Install (on the Cardputer Zero)

**One-liner (recommended)** — no clone, no compile, works from any folder:

```bash
curl -fsSL https://raw.githubusercontent.com/K9MKE/proxmark-cardputer-zero/main/get.sh | sudo bash
```

This downloads the prebuilt `.deb` and installs it with `apt`, so **Proxmark5**
appears in the launcher as a graphical app. Reboot once if it doesn't show up
right away. To install a specific version: `PM5APP_VERSION=0.4.0` before the pipe.

Equivalent manual package install:

```bash
curl -LO https://raw.githubusercontent.com/K9MKE/proxmark-cardputer-zero/main/release/pm5app_0.4.0_all.deb
sudo apt install ./pm5app_0.4.0_all.deb
```

**From a clone (for development)**:

```bash
git clone https://github.com/K9MKE/proxmark-cardputer-zero proxmark-cardputer
cd proxmark-cardputer
bash install.sh       # venv + GUI deps, launcher entry, udev rule, pm3 client
```

### Fast install — no on-device compile

Compiling the `pm3` client on the CM0 takes a long time. `install.sh` instead
tries to download a **prebuilt arm64 client** and just installs the small
runtime libraries (seconds, no compiler). The prebuilt binary is produced by the
[`Build pm3 client (arm64)`](.github/workflows/build-pm3.yml) GitHub Action and
attached as a release asset.

- Override the source with `PM3_PREBUILT_URL=<url> bash install.sh`.
- The asset must be **reachable** from the device. If the repo is private,
  either make it public, or pass a URL that includes a token. A public repo also
  removes the clone/token prompt entirely.
- Force a source build instead with `PM3_SOURCE=1 bash install.sh`.

To (re)build the prebuilt asset: GitHub → **Actions** → *Build pm3 client
(arm64)* → **Run workflow** (or push a `pm3-*` tag). It builds the client in an
arm64 Debian Bookworm container (client only, no Qt/Python) for a lean runtime.

Then launch **Proxmark5** from the HOME screen, or from a terminal:

```bash
pm5app-launch         # installed to /usr/local/bin
# or, from the repo:
bash run.sh
```

Build the `pm3` client once for the Proxmark5 (`install.sh` installs these deps
automatically; listed here for reference):

```bash
# Official RRG/Iceman build dependencies (Debian/Ubuntu/Raspberry Pi OS)
sudo apt-get install --no-install-recommends -y \
  git ca-certificates build-essential pkg-config libreadline-dev \
  gcc-arm-none-eabi libnewlib-dev qt6-base-dev libbz2-dev liblz4-dev \
  zlib1g-dev libbluetooth-dev libpython3-dev libssl-dev libgd-dev

git clone https://github.com/RfidResearchGroup/proxmark3.git
cd proxmark3
echo "PLATFORM=PM5" > Makefile.platform
make clean && make -j"$(nproc)" && sudo make install
# Client only (firmware flashed elsewhere)? Faster:  make clean && make client -j"$(nproc)"
```

### Run at boot on the LCD

```bash
sudo cp systemd/pm5app.service /etc/systemd/system/
sudo systemctl enable --now pm5app
```

## Try it without hardware

```bash
./dev.sh              # forces the simulator; explore the full GUI on any desktop
```

## Layout

```
pm5app/
  __main__.py       # entry -> ui.gui:main
  config.py         # paths, settings
  pm3/              # UI-agnostic backend (shared with the simulator)
    client.py       # pm3 subprocess driver (persistent session, multi-transport)
    transport.py    # USB / Bluetooth / WiFi-TCP connection specs + discovery
    mock.py         # simulator backend (opt-in via PM5APP_MOCK=1)
    commands.py     # read/clone/emulate/dump command builders
    parsers.py      # parse client output -> structured data
    classify.py     # card security database + clone/crack assessment
    wiegand.py      # Wiegand H10301 encode/decode
    models.py       # Tag / TagTech / CommandResult
  db/tagdb.py       # JSON tag database (atomic writes)
  ui/               # the graphical front-end
    gui.py          # app loop, screen stack, async worker, status bar
    fb.py           # framebuffer (/dev/fb0) output backend
    input.py        # evdev keyboard reader + Cardputer keymap
    theme.py draw.py widgets.py   # palette, primitives, reusable widgets
    screens/        # home, band, mifare, classify, tagdb, connection,
                    # wiegand, ndef, sniff, tune, console, settings, modals
tests/              # parser + tagdb + wiegand + classify unit tests
```

## Safety & scope

This tool is for **authorized** RFID research, access-control auditing and
cloning cards **you own or are permitted to test**. Writes to cards are guarded
by confirmation prompts (toggle in Settings). Cloning or emulating credentials
you don't own may be illegal.

## Config via environment

- `PM5APP_MOCK=1` — force the simulator
- `PM5APP_PORT=/dev/ttyACM0` — override device autodetection
- `PM5APP_DATA=<dir>` — override where the tag DB / dumps are stored
