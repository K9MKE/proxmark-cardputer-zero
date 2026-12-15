"""Connection transports for reaching the Proxmark.

The official client takes a single port argument and already knows how to speak
each transport, so our job is only to build the right port string and discover
candidates:

* USB     -> /dev/ttyACM* (CDC-ACM) or /dev/ttyUSB* (UART adapter)
* BT       -> `bt:AA:BB:CC:DD:EE:FF` (BlueShark add-on, BT-enabled client) or a
              bound rfcomm serial device /dev/rfcomm*
* WiFi/NET -> `tcp:host:port` (a remote Proxmark bridged over the network with
              ser2net/socat, or a wireless module exposing a TCP serial socket)
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from enum import Enum


class Transport(str, Enum):
    USB = "USB"
    BT = "Bluetooth"
    WIFI = "WiFi / Net"


@dataclass
class ConnSpec:
    transport: Transport
    port: str          # the exact string handed to the pm3 client
    label: str         # human-friendly name for the UI

    @property
    def icon(self) -> str:
        return {"USB": "USB", "Bluetooth": "BT", "WiFi / Net": "NET"}[self.transport.value]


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


def scan_bluetooth(timeout: int = 8) -> list[ConnSpec]:
    """Scan for BT devices via bluetoothctl; return likely Proxmark add-ons.

    Best-effort: on a device without bluetoothctl this returns [] and the UI
    lets the user type a MAC by hand.
    """
    if not shutil.which("bluetoothctl"):
        return list(discover_rfcomm())
    try:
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
        # Surface Proxmark-ish names first but keep them all.
        specs.append(ConnSpec(Transport.BT, f"bt:{mac}", f"{name} [{mac}]"))
    # Proxmark add-ons first.
    specs.sort(key=lambda s: 0 if re.search(r"pm3|proxmark|rdv", s.label, re.I) else 1)
    return specs


def make_bt(mac: str) -> ConnSpec:
    mac = mac.strip()
    if not mac.lower().startswith("bt:") and "/dev/" not in mac:
        mac = f"bt:{mac}"
    return ConnSpec(Transport.BT, mac, f"Bluetooth {mac}")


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
