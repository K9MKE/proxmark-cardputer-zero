"""Connection transports for reaching the Proxmark.

The official client takes a single port argument (`-p <port>`) and already knows
how to speak each transport, so our job is only to build the right port string,
discover candidates, and — for Bluetooth — handle the headless pairing that a
Cardputer has no desktop prompt for.

* USB      -> /dev/ttyACM* (CDC-ACM) or /dev/ttyUSB* (UART/BT dongle)
* Bluetooth-> `bt:AA:BB:CC:DD:EE:FF` (native BLE path, BlueShark/BWM add-on) or a
              bound rfcomm serial device /dev/rfcomm* (deprecated fallback)
* WiFi/NET -> `tcp:host:port` (a remote Proxmark bridged over the network with
              ser2net/socat, e.g. a Pi/host the device is plugged into)

Reference: RfidResearchGroup/proxmark3 doc/bt_manual_v10.md — the BlueShark
advertises as ``PM3_RDV4.0`` and pairs with PIN ``1234``; the client is launched
as ``proxmark3 -p bt:<mac>``.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from enum import Enum


class Transport(str, Enum):
    USB = "USB"
    BT = "Bluetooth"
    WIFI = "WiFi / Net"


# -- device models -----------------------------------------------------------
@dataclass(frozen=True)
class DeviceModel:
    key: str
    label: str
    transports: tuple[Transport, ...]
    note: str
    # Names the module advertises when scanning.
    bt_names: tuple[str, ...] = ()
    # "ble" -> native BLE (PM5 BWM): client uses `ble:<mac>`, no pairing/PIN.
    # "bt"  -> classic SPP (RDV4 BlueShark): client uses `bt:<mac>`, PIN pairing.
    bt_scheme: str = "ble"
    bt_pair: bool = False
    bt_pin: str = "1234"


DEVICE_MODELS: list[DeviceModel] = [
    DeviceModel(
        "pm5_bwm", "Iceman Proxmark5 + BWM",
        (Transport.USB, Transport.BT, Transport.WIFI),
        "USB (ttyACM) or the BWM over BLE. Advertises as 'Proxmark5', no PIN.",
        bt_names=("Proxmark5", "proxmark", "pm5"),
        bt_scheme="ble", bt_pair=False,
    ),
    DeviceModel(
        "rdv4", "Proxmark3 RDV4 + BlueShark",
        (Transport.USB, Transport.BT, Transport.WIFI),
        "USB or the RDV4 BlueShark (classic BT). Advertises 'PM3_RDV4.0', PIN 1234.",
        bt_names=("PM3_RDV4.0", "PM3_RDV4", "blueshark"),
        bt_scheme="bt", bt_pair=True, bt_pin="1234",
    ),
    DeviceModel(
        "easy", "Proxmark3 Easy (512k/256k)",
        (Transport.USB, Transport.WIFI),
        "USB only on the device itself; WiFi via a host bridge.",
    ),
    DeviceModel(
        "generic", "Other / Generic Proxmark",
        (Transport.USB, Transport.BT, Transport.WIFI),
        "Any Proxmark the official client supports (BLE by default).",
        bt_names=("Proxmark5", "pm3", "proxmark", "rdv"),
        bt_scheme="ble", bt_pair=False,
    ),
]

DEFAULT_MODEL_KEY = "pm5_bwm"


def model_by_key(key: str | None) -> DeviceModel:
    for m in DEVICE_MODELS:
        if m.key == key:
            return m
    return DEVICE_MODELS[0]


@dataclass
class ConnSpec:
    transport: Transport
    port: str          # the exact string handed to the pm3 client (-p <port>)
    label: str         # human-friendly name for the UI
    mac: str = ""      # for BT: the bare MAC, so we can pair/bind if needed

    @property
    def icon(self) -> str:
        return {"USB": "USB", "Bluetooth": "BT", "WiFi / Net": "NET"}[self.transport.value]

    def to_dict(self) -> dict:
        return {"transport": self.transport.value, "port": self.port,
                "label": self.label, "mac": self.mac}

    @classmethod
    def from_dict(cls, d: dict) -> "ConnSpec | None":
        try:
            return cls(Transport(d["transport"]), d["port"], d.get("label", d["port"]),
                       d.get("mac", ""))
        except Exception:  # noqa: BLE001
            return None


# -- discovery ---------------------------------------------------------------
_PM_RE = re.compile(r"proxmark|iceman|pm3|rdv", re.I)


def discover_usb() -> list[ConnSpec]:
    """Find every serial device, on either host port of the Cardputer Zero.

    In the Cardputer Zero's Host mode the CM0 feeds an internal USB hub that
    routes to BOTH the USB-A port and the left USB-C (USB-C1), so a Proxmark on
    either enumerates as /dev/ttyACM*. We also resolve /dev/serial/by-id/* for
    stable, descriptive names and to spot the Proxmark by its USB descriptor.
    """
    seen: dict[str, ConnSpec] = {}
    # Stable by-id links first — their names often contain "Proxmark"/"Iceman".
    for link in sorted(glob.glob("/dev/serial/by-id/*")):
        try:
            real = os.path.realpath(link)
        except OSError:
            continue
        name = os.path.basename(link)
        pretty = "Proxmark" if _PM_RE.search(name) else name[:28]
        seen[real] = ConnSpec(Transport.USB, real, f"{pretty} ({os.path.basename(real)})")
    for pat, kind in (("/dev/ttyACM*", "CDC"), ("/dev/ttyUSB*", "UART")):
        for p in sorted(glob.glob(pat)):
            real = os.path.realpath(p)
            if real in seen:
                continue
            seen[real] = ConnSpec(Transport.USB, p, f"{p} ({kind})")
    specs = list(seen.values())
    # Proxmark-looking (or CDC-ACM) first; UART adapters last.
    specs.sort(key=lambda s: 0 if _PM_RE.search(s.label) or "ACM" in s.label else 1)
    return specs


# -- bluetooth diagnostics (headless self-check) -----------------------------
def _run(cmd: list[str], timeout: int = 6) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)
    except Exception as e:  # noqa: BLE001
        return 1, str(e)


def unblock_bluetooth() -> None:
    """Best-effort clear of an rfkill soft-block on the BT radio."""
    if not shutil.which("rfkill"):
        return
    _run(["rfkill", "unblock", "bluetooth"])
    _run(["sudo", "-n", "rfkill", "unblock", "bluetooth"])


# Services that seize the BT controller on this hardware (the Cardputer Zero
# ships a P4wnP1 image). While any of these run, discovery is Rejected (0x0b).
CONFLICT_SERVICES = ("P4wnP1.service", "bluealsa-aplay.service", "bluealsa.service")


def _service_active(name: str) -> bool:
    _, out = _run(["systemctl", "is-active", name], timeout=4)
    return out.strip().startswith("active")


def free_bt_controller() -> list[str]:
    """Stop services that hold the BT controller so BlueZ can scan.

    Best-effort and non-interactive: needs passwordless sudo (the package ships
    a sudoers drop-in for exactly these commands). Returns the services stopped.
    """
    stopped = []
    for svc in CONFLICT_SERVICES:
        if _service_active(svc):
            _run(["sudo", "-n", "systemctl", "stop", svc], timeout=8)
            if not _service_active(svc):
                stopped.append(svc)
    if stopped:
        _run(["sudo", "-n", "systemctl", "restart", "bluetooth"], timeout=10)
        time.sleep(1.0)
    return stopped


def ble_is_connected(mac: str) -> bool:
    """True if BlueZ currently holds a connection to this device."""
    if not mac or not shutil.which("bluetoothctl"):
        return False
    _, out = _run(["bluetoothctl", "info", mac], timeout=6)
    return bool(re.search(r"Connected:\s*yes", out, re.I))


def ble_release(mac: str) -> None:
    """Release any BlueZ hold on the BWM so pm3 can grab it exclusively.

    pm3 opens the BLE/GATT link itself and needs *exclusive* access. If
    bluetoothd auto-connected to the Proxmark after a scan (or a previous
    attempt left a GATT handle open), pm3 fails with "Device or resource busy".
    We disconnect it in BlueZ, and remove it from the managed-device list so
    bluetoothd won't auto-reconnect and race pm3. pm3 connects by MAC directly,
    so removing it from the cache costs nothing.
    """
    if not mac or not shutil.which("bluetoothctl"):
        return
    _run(["bluetoothctl", "disconnect", mac], timeout=8)
    # Stop auto-reconnect: untrust + remove the managed device record.
    _run(["bluetoothctl", "untrust", mac], timeout=4)
    _run(["bluetoothctl", "remove", mac], timeout=6)
    time.sleep(0.8)


def bt_diagnostics() -> list[tuple[str, bool, str]]:
    """Return (label, ok, detail) checks explaining why BT may see nothing."""
    out: list[tuple[str, bool, str]] = []
    # 1. bluetoothctl present?
    if not shutil.which("bluetoothctl"):
        out.append(("bluez", False, "not installed — sudo apt install bluez"))
        return out
    out.append(("bluez", True, "installed"))
    # 2b. a service holding the controller (P4wnP1 / bluealsa)?
    held = [s for s in CONFLICT_SERVICES if _service_active(s)]
    if held:
        name = held[0].replace(".service", "")
        out.append(("holder", False,
                    f"{name} owns the radio — sudo systemctl stop {held[0]}"))
    # 2. rfkill soft/hard block?
    if shutil.which("rfkill"):
        _, rk = _run(["rfkill", "list", "bluetooth"])
        blocked = re.search(r"Soft blocked:\s*yes|Hard blocked:\s*yes", rk, re.I)
        out.append(("radio", not blocked,
                    "BLOCKED — sudo rfkill unblock bluetooth" if blocked else "unblocked"))
    # 3. service running?
    _, act = _run(["systemctl", "is-active", "bluetooth"])
    running = act.strip().startswith("active")
    out.append(("service", running,
                "active" if running else "stopped — sudo systemctl start bluetooth"))
    # 4. controller present & powered?
    _, show = _run(["bluetoothctl", "show"])
    has_ctrl = "Controller" in show
    powered = re.search(r"Powered:\s*yes", show, re.I)
    if not has_ctrl:
        out.append(("adapter", False, "no BT controller found (hciX missing)"))
    else:
        out.append(("adapter", bool(powered),
                    "powered on" if powered else "off — toggling on"))
    return out


def discover_rfcomm() -> list[ConnSpec]:
    specs = []
    for p in sorted(glob.glob("/dev/rfcomm*")):
        specs.append(ConnSpec(Transport.BT, p, f"{p} (bound rfcomm)"))
    return specs


def _name_matches(name: str, model: DeviceModel | None) -> bool:
    hay = name.lower()
    names = model.bt_names if model else ()
    if any(n.lower() in hay for n in names):
        return True
    return bool(re.search(r"pm3|proxmark|rdv|blueshark|iceman", hay, re.I))


# Trailing fields bluetoothctl prints that are NOT a device name.
_BT_FIELD = re.compile(r"^(RSSI|Connected|Paired|Trusted|Bonded|Blocked|"
                       r"LegacyPairing|ServicesResolved|TxPower|ManufacturerData|"
                       r"ServiceData|UUIDs?|Icon|Class|Appearance|Modalias|"
                       r"AdvertisingFlags|WakeAllowed|Alias)\b", re.I)


def _clean_name(raw: str, mac: str) -> str:
    raw = strip_ansi_local(raw).strip()
    if raw.lower().startswith("name:"):
        raw = raw[5:].strip()
    if not raw or _BT_FIELD.match(raw):
        return ""                      # a property update, not a human name
    alnum = re.sub(r"[^0-9A-Fa-f]", "", raw).upper()
    if alnum == re.sub(r"[^0-9A-Fa-f]", "", mac).upper():
        return ""                      # name is just the MAC again
    return raw


def strip_ansi_local(s: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", s)


def scan_bluetooth(timeout: int = 12, model: DeviceModel | None = None) -> list[ConnSpec]:
    """Scan for BLE/BT devices via bluetoothctl; Proxmark add-ons surface first.

    The BlueShark/BWM is a BLE peripheral, so we unblock rfkill, power the
    controller on, run a timed scan, and parse BOTH the live ``[NEW]/[CHG]``
    stream and the cached ``devices`` list — the cache alone often misses a
    freshly-powered module. Without bluetoothctl we fall back to bound rfcomm
    ports and let the user type a MAC by hand.
    """
    if not shutil.which("bluetoothctl"):
        return list(discover_rfcomm())
    unblock_bluetooth()
    free_bt_controller()          # P4wnP1/bluealsa otherwise block discovery
    _run(["bluetoothctl", "power", "on"], timeout=6)
    _run(["bluetoothctl", "agent", "on"], timeout=4)
    # Timed scan; capture the live discovery stream.
    _, stream = _run(["bluetoothctl", "--timeout", str(timeout), "scan", "on"],
                     timeout=timeout + 6)
    _, cached = _run(["bluetoothctl", "devices"], timeout=6)

    names: dict[str, str] = {}         # MAC -> best name seen
    for line in (stream + "\n" + cached).splitlines():
        line = strip_ansi_local(line).strip()
        m = re.search(r"Device\s+([0-9A-F]{2}(?::[0-9A-F]{2}){5})\s*(.*)", line, re.I)
        if not m:
            continue
        mac = m.group(1).upper()
        nm = _clean_name(m.group(2), mac)
        if nm or mac not in names:
            names[mac] = nm or names.get(mac, "")

    scheme = (model.bt_scheme if model else "ble")
    specs = list(discover_rfcomm())
    for mac, nm in names.items():
        label = f"{nm} [{mac}]" if nm else f"(unnamed) [{mac}]"
        specs.append(ConnSpec(Transport.BT, f"{scheme}:{mac}", label, mac=mac))
    # Known Proxmark modules first, by the chosen model's advertised names.
    specs.sort(key=lambda s: 0 if _name_matches(s.label, model) else 1)
    return specs


# -- bluetooth pairing (headless) --------------------------------------------
@dataclass
class PairResult:
    ok: bool
    log: list[str] = field(default_factory=list)
    hint: str = ""


def pair_bluetooth(mac: str, pin: str = "1234", timeout: int = 25) -> PairResult:
    """Pair + trust a BlueShark/BWM over bluetoothctl, non-interactively.

    The Cardputer has no desktop pairing dialog, so we drive bluetoothctl with a
    scripted session and feed the fixed PIN. Best-effort: if the controller's SSP
    "just works" (no PIN), the PIN line is simply ignored.
    """
    mac = mac.strip().upper()
    if not re.match(r"^[0-9A-F:]{17}$", mac):
        return PairResult(False, [f"Not a MAC address: {mac}"],
                          hint="Scan again or type AA:BB:CC:DD:EE:FF")
    if not shutil.which("bluetoothctl"):
        return PairResult(False, ["bluetoothctl not installed"],
                          hint="sudo apt install bluez, then retry")
    script = "\n".join([
        "power on", "agent on", "default-agent", "pairable on",
        "scan on", f"remove {mac}", f"pair {mac}", pin,
        f"trust {mac}", "scan off", "quit", "",
    ])
    try:
        proc = subprocess.run(["bluetoothctl"], input=script, text=True,
                              capture_output=True, timeout=timeout)
        out = proc.stdout + proc.stderr
    except subprocess.TimeoutExpired as e:  # noqa: BLE001
        out = (e.stdout or "") + (e.stderr or "")
    except Exception as e:  # noqa: BLE001
        return PairResult(False, [str(e)], hint="Check Bluetooth is on")
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    ok = bool(re.search(r"Pairing successful|Paired: yes|already.*paired", out, re.I))
    # Trust alone is enough for the client to reconnect even if 'pair' was a no-op.
    trusted = bool(re.search(r"Trusted: yes|trust succeeded", out, re.I))
    tail = lines[-6:] if lines else ["(no output)"]
    if ok or trusted:
        return PairResult(True, tail)
    hint = "If it fails, pair once from a phone/PC, or run: bluetoothctl"
    return PairResult(False, tail, hint=hint)


def bind_rfcomm(mac: str, channel: int = 0) -> tuple[bool, str]:
    """Bind a classic rfcomm serial port (deprecated fallback). Needs root."""
    mac = mac.strip().upper()
    if not shutil.which("rfcomm"):
        return False, "rfcomm not installed (sudo apt install bluez)"
    try:
        r = subprocess.run(["sudo", "rfcomm", "bind", str(channel), mac],
                           capture_output=True, text=True, timeout=10)
    except Exception as e:  # noqa: BLE001
        return False, str(e)
    if r.returncode == 0:
        return True, f"/dev/rfcomm{channel}"
    return False, (r.stderr or r.stdout or "rfcomm bind failed").strip()


# -- spec builders -----------------------------------------------------------
def make_usb(dev: str) -> ConnSpec:
    dev = dev.strip()
    return ConnSpec(Transport.USB, dev, dev)


def _bare_mac(raw: str) -> str:
    raw = raw.strip()
    for pfx in ("ble:", "bt:"):
        if raw.lower().startswith(pfx):
            raw = raw[len(pfx):]
            break
    return raw.strip().upper()


def make_ble(mac: str) -> ConnSpec:
    """Native BLE connection (PM5 BWM): client uses `ble:<mac>`, no pairing."""
    raw = mac.strip()
    if "/dev/" in raw:
        return ConnSpec(Transport.BT, raw, f"Bluetooth {raw}")
    bare = _bare_mac(raw)
    return ConnSpec(Transport.BT, f"ble:{bare}", f"BWM/BLE {bare}", mac=bare)


def make_bt(mac: str, scheme: str = "bt") -> ConnSpec:
    """Classic BT (RDV4 BlueShark, `bt:<mac>`) or BLE when scheme='ble'."""
    raw = mac.strip()
    if "/dev/" in raw:                       # a bound rfcomm device path
        return ConnSpec(Transport.BT, raw, f"Bluetooth {raw}")
    if raw.lower().startswith("ble:"):
        return make_ble(raw)
    bare = _bare_mac(raw)
    tag = "BWM/BLE" if scheme == "ble" else "BlueShark"
    return ConnSpec(Transport.BT, f"{scheme}:{bare}", f"{tag} {bare}", mac=bare)


def make_tcp(host: str, port: int = 18888) -> ConnSpec:
    host = host.strip()
    if host.startswith(("tcp:", "udp:")):
        spec = host
    elif ":" in host:                 # host already carries a port
        spec = f"tcp:{host}"
    else:
        spec = f"tcp:{host}:{port}"
    return ConnSpec(Transport.WIFI, spec, f"Network {spec}")


def default_spec() -> ConnSpec | None:
    env = os.environ.get("PM5APP_PORT")
    if env:
        if env.startswith(("tcp:", "udp:")):
            return ConnSpec(Transport.WIFI, env, env)
        if env.startswith("ble:"):
            return make_ble(env)
        if env.startswith("bt:"):
            return make_bt(env)
        return ConnSpec(Transport.USB, env, env)
    usb = discover_usb()
    return usb[0] if usb else None
