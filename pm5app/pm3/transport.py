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
    # BlueShark/BWM advertises under these names when scanning.
    bt_names: tuple[str, ...] = ()
    bt_pin: str = "1234"


DEVICE_MODELS: list[DeviceModel] = [
    DeviceModel(
        "pm5_bwm", "Iceman Proxmark5 + BWM",
        (Transport.USB, Transport.BT, Transport.WIFI),
        "USB (ttyACM) or BlueShark Wireless (BWM) over Bluetooth. PIN 1234.",
        bt_names=("PM3_RDV4.0", "PM3_RDV4", "iceman", "blueshark", "pm3"),
    ),
    DeviceModel(
        "rdv4", "Proxmark3 RDV4 (+BlueShark)",
        (Transport.USB, Transport.BT, Transport.WIFI),
        "USB or the RDV4 BlueShark add-on over Bluetooth. PIN 1234.",
        bt_names=("PM3_RDV4.0", "PM3_RDV4", "blueshark", "pm3"),
    ),
    DeviceModel(
        "easy", "Proxmark3 Easy (512k/256k)",
        (Transport.USB, Transport.WIFI),
        "USB only on the device itself; WiFi via a host bridge.",
    ),
    DeviceModel(
        "generic", "Other / Generic Proxmark",
        (Transport.USB, Transport.BT, Transport.WIFI),
        "Any Proxmark the official client supports.",
        bt_names=("pm3", "proxmark", "rdv"),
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
def discover_usb() -> list[ConnSpec]:
    specs = []
    for pat, kind in (("/dev/ttyACM*", "CDC"), ("/dev/ttyUSB*", "UART")):
        for p in sorted(glob.glob(pat)):
            specs.append(ConnSpec(Transport.USB, p, f"{p} ({kind})"))
    return specs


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


def scan_bluetooth(timeout: int = 10, model: DeviceModel | None = None) -> list[ConnSpec]:
    """Scan for BT devices via bluetoothctl; Proxmark add-ons surface first.

    Best-effort: without bluetoothctl this returns any bound rfcomm ports so the
    UI can still offer something, plus lets the user type a MAC by hand.
    """
    if not shutil.which("bluetoothctl"):
        return list(discover_rfcomm())
    try:
        subprocess.run(["bluetoothctl", "power", "on"],
                       capture_output=True, timeout=6)
        subprocess.run(["bluetoothctl", "--timeout", str(timeout), "scan", "on"],
                       capture_output=True, timeout=timeout + 4)
        out = subprocess.run(["bluetoothctl", "devices"],
                             capture_output=True, text=True, timeout=6).stdout
    except Exception:  # noqa: BLE001
        return list(discover_rfcomm())
    specs = list(discover_rfcomm())
    for line in out.splitlines():
        m = re.match(r"Device ([0-9A-F:]{17})\s+(.*)", line.strip(), re.I)
        if not m:
            continue
        mac, name = m.group(1), m.group(2)
        specs.append(ConnSpec(Transport.BT, f"bt:{mac}", f"{name} [{mac}]", mac=mac))
    # Known Proxmark add-ons first, by the chosen model's advertised names.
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


def make_bt(mac: str) -> ConnSpec:
    raw = mac.strip()
    if "/dev/" in raw:                       # a bound rfcomm device path
        return ConnSpec(Transport.BT, raw, f"Bluetooth {raw}")
    bare = raw[3:] if raw.lower().startswith("bt:") else raw
    bare = bare.strip().upper()
    return ConnSpec(Transport.BT, f"bt:{bare}", f"BlueShark {bare}", mac=bare)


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
        if env.startswith("bt:"):
            return make_bt(env)
        return ConnSpec(Transport.USB, env, env)
    usb = discover_usb()
    return usb[0] if usb else None
