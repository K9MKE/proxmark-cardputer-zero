"""Wrapper around the official `proxmark3` / `pm3` client.

Design notes
------------
We never re-implement the RF protocol. The Proxmark5 uses the same client as
the Proxmark3 (built with PLATFORM=PM5), so we drive that client and parse its
text output.

Transports (USB / Bluetooth / WiFi-TCP) are selected by handing the client the
right port string — see transport.py. The client itself speaks each transport.

Two execution strategies:

* Persistent interactive session (preferred): spawn `pm3 <port>` once and feed
  commands over stdin, reading back until a unique sentinel. Keeps the link to
  the device warm, which matters a lot for responsiveness on the Cardputer.
* One-shot (`pm3 -c "<cmd>"`) as a fallback.

If no device is present (or PM5APP_MOCK=1), a MockPM3 backend is used so the
whole GUI is usable for development and demos without hardware.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
import time
import uuid
from typing import Optional

from .models import CommandResult
from .transport import ConnSpec, Transport, default_spec


def find_pm3_binary() -> Optional[str]:
    for name in ("pm3", "proxmark3"):
        for d in os.environ.get("PATH", "").split(os.pathsep):
            p = os.path.join(d, name)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return p
    for p in ("/usr/local/bin/pm3", os.path.expanduser("~/proxmark3/pm3")):
        if os.path.isfile(p):
            return p
    return None


class PM3Client:
    """Synchronous driver. Call from a worker thread (Textual @work)."""

    PROMPT_TIMEOUT = 25.0

    def __init__(self, spec: Optional[ConnSpec] = None, binary: Optional[str] = None,
                 force_mock: Optional[bool] = None):
        self.binary = binary or find_pm3_binary()
        self.spec = spec or default_spec()
        if force_mock is None:
            force_mock = os.environ.get("PM5APP_MOCK") == "1"
        # Simulator is OPT-IN only (PM5APP_MOCK=1). On real hardware we talk to
        # the device; with no device present the client reports offline/errors
        # rather than silently simulating.
        self.mock = force_mock
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._mockbackend = None
        if self.mock:
            from .mock import MockPM3
            self._mockbackend = MockPM3()

    # -- lifecycle ---------------------------------------------------------
    @property
    def backend_name(self) -> str:
        if self.mock:
            return "SIMULATOR"
        return self.spec.icon if self.spec else "—"

    @property
    def connected(self) -> bool:
        if self.mock:
            return True
        return self._proc is not None and self._proc.poll() is None

    def set_connection(self, spec: ConnSpec) -> CommandResult:
        """Switch transport: close any session and connect to the new spec."""
        self.close()
        self.spec = spec
        # Only simulate when explicitly asked (PM5APP_MOCK=1). A MISSING client
        # is a real error the user must fix, not something to paper over with
        # the simulator — otherwise "connected" would be a lie.
        self.mock = os.environ.get("PM5APP_MOCK") == "1"
        if self.mock and self._mockbackend is None:
            from .mock import MockPM3
            self._mockbackend = MockPM3()
        return self.connect()

    def connect(self) -> CommandResult:
        if self.mock:
            return self._mockbackend.run("hw version")
        if not self.binary:
            return CommandResult("connect", False, "",
                                 error="pm3 client not installed")
        if self.spec is None:
            return CommandResult("connect", False, "",
                                 error="No Proxmark device found (USB/BT/WiFi)")
        with self._lock:
            if self._proc and self._proc.poll() is None:
                return CommandResult("connect", True, "already connected")
            try:
                # Documented form: `proxmark3 -p <port>` / `pm3 -p <port>`,
                # where <port> is a device path, bt:<mac>, or tcp:host:port.
                self._proc = subprocess.Popen(
                    [self.binary, "-p", self.spec.port],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, bufsize=1,
                )
            except Exception as e:  # noqa: BLE001
                return CommandResult("connect", False, "", error=str(e))
        banner = self._read_until_prompt(timeout=self.PROMPT_TIMEOUT)
        if self._proc.poll() is not None or "pm3 -->" not in banner:
            # The client exited or never reached its prompt — surface why.
            err = self._first_error(banner) or "no response from device"
            self.close()
            return CommandResult("connect", False, banner, error=err)
        return CommandResult("connect", True, f"connected {self.spec.label}\n{banner}")

    @staticmethod
    def _first_error(text: str) -> str:
        for ln in text.splitlines():
            s = ln.strip()
            if re.search(r"error|fail|not found|no such|cannot|timeout|refused",
                         s, re.I):
                return s[:120]
        return ""

    def test(self) -> CommandResult:
        """Verify a live link and return the device's hw status/version."""
        if self.mock:
            return self._mockbackend.run("hw version")
        if not self.connected:
            r = self.connect()
            if not r.ok:
                return r
        return self.run("hw status")

    def close(self) -> None:
        if self.mock:
            return
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    self._proc.stdin.write("quit\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=3)
                except Exception:  # noqa: BLE001
                    self._proc.kill()
            self._proc = None

    # -- command execution -------------------------------------------------
    def run(self, command: str, timeout: Optional[float] = None) -> CommandResult:
        if self.mock:
            return self._mockbackend.run(command)
        if not self.binary or self.spec is None:
            return self.connect()   # returns a clear error result
        timeout = timeout or self.PROMPT_TIMEOUT
        t0 = time.time()
        with self._lock:
            if not self._proc or self._proc.poll() is not None:
                self._lock.release()
                try:
                    self.connect()
                finally:
                    self._lock.acquire()
            if not self._proc or self._proc.poll() is not None:
                return CommandResult(command, False, "", error="not connected")
            sentinel = f"PM5APP_{uuid.uuid4().hex[:10]}"
            try:
                self._proc.stdin.write(command + "\n")
                self._proc.stdin.write(f"rem {sentinel}\n")
                self._proc.stdin.flush()
            except Exception as e:  # noqa: BLE001
                return CommandResult(command, False, "", error=str(e))
            raw = self._read_until(sentinel, timeout)
        ok = "error" not in raw.lower() or "no known" not in raw.lower()
        return CommandResult(command, ok, raw, duration=time.time() - t0)

    # -- low level readers -------------------------------------------------
    def _read_until(self, sentinel: str, timeout: float) -> str:
        buf, deadline = [], time.time() + timeout
        while time.time() < deadline:
            line = self._proc.stdout.readline()
            if not line:
                break
            if sentinel in line:
                break
            buf.append(line)
        return "".join(buf)

    def _read_until_prompt(self, timeout: float) -> str:
        buf, deadline = [], time.time() + timeout
        while time.time() < deadline:
            line = self._proc.stdout.readline()
            if not line:
                break
            buf.append(line)
            if "pm3 -->" in line:
                break
        return "".join(buf)
