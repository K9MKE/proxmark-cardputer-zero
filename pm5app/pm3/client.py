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
import select
import subprocess
import threading
import time
from typing import Optional

from .models import CommandResult
from .transport import ConnSpec, Transport, default_spec

try:
    from ..config import log as _log
except Exception:  # noqa: BLE001
    def _log(_msg: str) -> None:  # pragma: no cover
        pass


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
        # Reentrant: connect() holds it across its whole drain so no other
        # thread (e.g. the web /status poller) can read the pm3 stream at the
        # same time, yet connect() can still call _run_once() for the warm-up.
        self._lock = threading.RLock()
        self._mockbackend = None
        # Back-off so an auto-reconnect (triggered by each queued command) can't
        # hammer pm3 in a tight loop when the device is down/busy/out of battery.
        self._fail_at = 0.0          # when the last connect failed
        self._backoff = 0.0          # seconds to wait before the next auto-try
        self.last_battery: dict = {}  # latest parsed Proxmark/BWM battery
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

    def connect(self, _internal: bool = False) -> CommandResult:
        if self.mock:
            return self._mockbackend.run("hw version")
        if not self.binary:
            return CommandResult("connect", False, "",
                                 error="pm3 client not installed")
        if self.spec is None:
            return CommandResult("connect", False, "",
                                 error="No Proxmark device found (USB/BT/WiFi)")
        # Auto-reconnects (from queued commands) honour a growing back-off so a
        # down/busy device isn't hammered. A user-initiated connect (_internal
        # False) always attempts and clears the back-off.
        if _internal and self._backoff:
            wait = self._backoff - (time.time() - self._fail_at)
            if wait > 0:
                return CommandResult("connect", False, "",
                                     error=f"backing off {wait:.0f}s after a "
                                           "failed connect")
        # Hold the lock across the ENTIRE connect (spawn + drain + warm-up).
        # Otherwise another thread — e.g. the web /status poller calling run()
        # — reads the pm3 stdout fd at the same time as our connect drain, the
        # bytes get split between the two readers, and both see "no prompt".
        # That concurrent-read race is the real cause of the BLE flakiness:
        # 0.4s bogus completions and one command's output leaking into the next.
        with self._lock:
            if self._proc and self._proc.poll() is None:
                return CommandResult("connect", True, "already connected")
            try:
                # Documented form: `proxmark3 -p <port>` / `pm3 -p <port>`,
                # where <port> is a device path, ble:<mac>, bt:<mac>, or
                # tcp:host:port.
                argv = [self.binary, "-p", self.spec.port]
                # --wait polls for a *serial port node* to appear; it only
                # makes sense for a /dev/tty* path. On a ble:/bt:/tcp: port
                # that node never shows up, so --wait just burns the whole
                # timeout and the connect looks like "no response". The manual
                # `pm3 -p ble:<mac>` that worked for the BWM used no --wait.
                if self.spec.port.startswith("/dev/"):
                    argv.append("--wait")
                _log(f"CONNECT {' '.join(argv)}")
                # Binary, unbuffered: the interactive prompt ("pm5 --> ") is
                # printed WITHOUT a trailing newline, so line-based reads would
                # block forever. We drain the raw fd with select instead.
                # The prebuilt client is a Qt build; in our headless framebuffer
                # it prints "Could not find the Qt platform plugin wayland".
                # Force the offscreen platform so Qt never hunts for a display.
                env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
                self._proc = subprocess.Popen(
                    argv,
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, bufsize=0, env=env,
                )
            except Exception as e:  # noqa: BLE001
                _log(f"CONNECT spawn-fail: {e}")
                return CommandResult("connect", False, "", error=str(e))
            # BLE GATT setup is a lot slower to reach the prompt than USB
            # serial, especially on the first connect — give it room. During
            # connect a silence gap is NOT completion (pm3 is still opening the
            # link), so wait for the real prompt (idle_done=False).
            ctimeout = 60.0 if self.spec.port.startswith("ble:") else self.PROMPT_TIMEOUT
            # If pm3 prints a fatal line (handshake failed, link busy, bad port)
            # it then just sits there — bail immediately on that instead of
            # waiting out the whole 60s window.
            banner, saw_prompt = self._drain(timeout=ctimeout, idle_done=False,
                                             fail_re=self._CONNECT_FAIL_RE)
            if self._proc.poll() is not None or not saw_prompt:
                err = self._first_error(banner) or "no response from device"
                _log(f"CONNECT fail: {err}\n--- pm3 banner ---\n"
                     f"{banner.strip()[-800:]}")
                self.close()   # RLock: safe to re-enter
                # Grow the back-off (3s → 6 → 12 → 24 → cap 30s) so queued
                # commands don't re-trigger connect in a tight loop.
                self._fail_at = time.time()
                self._backoff = min(max(self._backoff * 2, 3.0), 30.0)
                self._maybe_battery(banner)
                return CommandResult("connect", False, banner, error=err)
            _log(f"CONNECT ok: {self.spec.label}")
            self._backoff = 0.0      # connected — clear any back-off
            self._maybe_battery(banner)
            if self._is_ble:
                # Let the freshly-opened BLE link settle, then prime it with a
                # throwaway command so the caller's first real command isn't the
                # one that gets dropped. Still under the lock (RLock), so no
                # other thread races the fd during the warm-up either.
                time.sleep(1.2)
                warm = self._run_once("hw status", 15.0)
                self._maybe_battery(warm.raw)
            return CommandResult("connect", True,
                                 f"connected {self.spec.label}\n{banner}")

    def _maybe_battery(self, text: str) -> None:
        """Parse Proxmark/BWM battery from any output and remember it."""
        try:
            from .parsers import parse_battery
            b = parse_battery(text or "")
            if b:
                self.last_battery = b
                if b.get("critical"):
                    _log(f"BATTERY critical: {b}")
        except Exception:  # noqa: BLE001
            pass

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
                    self._proc.stdin.write(b"quit\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=3)
                except Exception:  # noqa: BLE001
                    self._proc.kill()
            self._proc = None
            _log("CLOSE")
        # For BLE, release the device in BlueZ so pm3 (or a manual CLI) isn't
        # locked out by a leftover GATT handle next time ("resource busy").
        if self.spec and str(self.spec.port).startswith("ble:"):
            try:
                from .transport import ble_release
                ble_release(self.spec.mac or self.spec.port.split(":", 1)[-1])
            except Exception as e:  # noqa: BLE001
                _log(f"CLOSE ble_release fail: {e}")

    # -- command execution -------------------------------------------------
    @property
    def _is_ble(self) -> bool:
        return bool(self.spec and str(self.spec.port).startswith("ble:"))

    def run(self, command: str, timeout: Optional[float] = None) -> CommandResult:
        if self.mock:
            return self._mockbackend.run(command)
        if not self.binary or self.spec is None:
            return self.connect()   # returns a clear error result
        # BLE round-trips are slower than USB; give each command more room.
        if timeout is None:
            timeout = 40.0 if self._is_ble else self.PROMPT_TIMEOUT
        res = self._run_once(command, timeout)
        # The BWM's BLE link occasionally drops a round-trip — the classic
        # symptom is the first command after connect timing out while the next
        # succeeds. Retry once on a dropped/comms-failed command (not on a
        # clean "no tag" result) so a single lost packet isn't a hard failure.
        if self._is_ble and self._should_retry(res):
            _log(f"RUN retry(BLE) {command!r}")
            time.sleep(0.5)
            res = self._run_once(command, timeout)
        return res

    @staticmethod
    def _should_retry(res: CommandResult) -> bool:
        if res.error:                       # no prompt / link dropped
            return True
        # pm3 printed the prompt but an ARM round-trip failed mid-command.
        return bool(re.search(r"Failed to get current device|"
                              r"Communicating with Proxmark3 device failed",
                              res.raw, re.I))

    def _run_once(self, command: str, timeout: float) -> CommandResult:
        t0 = time.time()
        with self._lock:
            if not self._proc or self._proc.poll() is not None:
                self._lock.release()
                try:
                    self.connect(_internal=True)   # honour back-off
                finally:
                    self._lock.acquire()
            if not self._proc or self._proc.poll() is not None:
                return CommandResult(command, False, "", error="not connected")
            try:
                self._proc.stdin.write((command + "\n").encode())
                self._proc.stdin.flush()
            except Exception as e:  # noqa: BLE001
                _log(f"RUN write-fail {command!r}: {e}")
                return CommandResult(command, False, "", error=str(e))
            # Output ends when the prompt reprints (…-->) or the stream goes
            # quiet (pm3 is idle, waiting for the next command).
            raw, saw_prompt = self._drain(timeout)
        dur = time.time() - t0
        err = None
        if not saw_prompt:
            err = "timeout / link dropped (no prompt)"
        elif re.search(r"\b(fatal|not connected|offline|no response)\b", raw, re.I):
            err = self._first_error(raw)
        ok = err is None
        _log(f"RUN {command!r} ok={ok} dur={dur:.1f}s "
             f"lines={raw.count(chr(10))} err={err or '-'}")
        if "hw status" in command or re.search(r"batt", raw, re.I):
            self._maybe_battery(raw)
        return CommandResult(command, ok, raw, error=err, duration=dur)

    # -- low level reader --------------------------------------------------
    # The client prompt varies by board/mode: "[usb] pm3 -->", "pm5 -->",
    # "[usb|script] pm5 -->", "[ble] pm3 -->"… and crucially it is printed
    # WITHOUT a trailing newline, so we detect the arrow in the raw buffer and
    # also treat an idle stream (pm3 waiting for input) as command-complete.
    _PROMPT = b"-->"
    _IDLE = 0.4          # seconds of silence that means "command finished"
    # Fatal lines pm3 prints during a failed connect, after which it just hangs.
    _CONNECT_FAIL_RE = re.compile(
        rb"Communicating with Proxmark3 device failed|"
        rb"cannot connect to|resource busy|invalid serial port|"
        rb"ERROR:.*serial port", re.I)

    def _drain(self, timeout: float, idle_done: bool = True, fail_re=None):
        """Read the pm3 stream until the prompt reprints or it goes quiet.

        Returns (decoded_text, saw_prompt). Robust to the newline-less prompt
        and to commands that emit nothing.

        idle_done=True (command execution): a pause after output means pm3 is
        idle at its prompt — treat it as complete.

        idle_done=False (connecting): a pause does NOT mean done. While opening
        a BLE/GATT link pm3 prints a few banner lines and then goes SILENT for
        several seconds before the prompt appears. We must wait for the actual
        prompt (or the process to exit, or the timeout) and never bail on a
        silence gap — otherwise every BLE connect looks like "no response".
        """
        fd = self._proc.stdout.fileno()
        buf = b""
        deadline = time.time() + timeout
        saw_prompt = False
        got_any = False
        while time.time() < deadline:
            if self._proc.poll() is not None:
                try:
                    rest = self._proc.stdout.read()
                    if rest:
                        buf += rest
                except Exception:  # noqa: BLE001
                    pass
                break
            r, _, _ = select.select([fd], [], [], self._IDLE)
            if r:
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                got_any = True
                # Prompt reprinted after this command's output -> done.
                if self._PROMPT in buf.rsplit(b"\n", 1)[-1]:
                    saw_prompt = True
                    break
                # A fatal connect line means pm3 won't reach a prompt — stop now
                # instead of waiting out the full timeout.
                if fail_re is not None and fail_re.search(buf):
                    break
            elif got_any and idle_done:
                # Quiet after producing output: pm3 is idle at its prompt.
                saw_prompt = self._PROMPT in buf or saw_prompt
                break
            # else: still connecting / waiting for first byte -> keep waiting
            # until the prompt shows up or we hit the deadline.
        return buf.decode(errors="replace"), (saw_prompt or self._PROMPT in buf)
