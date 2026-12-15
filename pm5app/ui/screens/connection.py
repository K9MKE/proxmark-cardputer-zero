"""Connection manager — pick your Proxmark, then connect over USB / BT / WiFi."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ActionBar, LogView, action_hints
from .. import draw, theme as T
from .modals import NameInput, Picker
from ...pm3 import transport as TR


class ConnectionScreen(Screen):
    title = "Connect"

    def __init__(self, app):
        super().__init__(app)
        self.bar = ActionBar((6, T.H - 30, T.W - 12, 15),
                             [("model", "Device"), ("usb", "USB"), ("bt", "BT"),
                              ("wifi", "WiFi"), ("test", "Test"), ("dc", "Off")])
        self.log = LogView((6, 58, T.W - 12, T.H - 58 - 32))
        self._model = TR.model_by_key(self.services.settings["device_model"])
        self.log.write(f"Device: {self._model.label}", T.ACCENT)
        self.log.write(self._model.note, T.TEXT_DIM)
        c = self.services.client
        if not c.binary and not c.mock:
            self.log.write("! pm3 client NOT installed.", T.BAD)
            self.log.write("Re-run get.sh to install it, then reconnect.", T.WARN)

    # -- actions ---------------------------------------------------------
    def on_action(self, a):
        if a == "left":
            self.bar.move(-1)
        elif a == "right":
            self.bar.move(1)
        elif a == "ok":
            {"model": self._pick_model, "usb": self._usb, "bt": self._bt,
             "wifi": self._wifi, "test": self._test, "dc": self._off}[self.bar.current()]()

    # -- device model ----------------------------------------------------
    def _pick_model(self):
        items = [(m.key, m.label) for m in TR.DEVICE_MODELS]
        self.app.push(Picker(self.app, "Which Proxmark?", items, self._set_model))

    def _set_model(self, key):
        self._model = TR.model_by_key(key)
        self.services.settings["device_model"] = self._model.key
        self.log.write(f"Device: {self._model.label}", T.ACCENT)
        ts = ", ".join(t.value for t in self._model.transports)
        self.log.write(f"Transports: {ts}", T.TEXT_DIM)

    # -- USB -------------------------------------------------------------
    def _usb(self):
        specs = TR.discover_usb()
        if not specs:
            self.log.write("No USB serial device found.", T.BAD)
            self.log.write("Set the USB Switch to HOST mode (right slider).", T.WARN)
            self.log.write("Use USB-A or USB-C1 (host), not USB-C2 (charge).", T.TEXT_DIM)
            self.log.write("Then check: ls /dev/ttyACM*", T.TEXT_DIM)
            return
        if len(specs) == 1:
            self._apply(specs[0]); return
        items = [(str(i), s.label) for i, s in enumerate(specs)]
        self.app.push(Picker(self.app, "USB device", items,
                             lambda i: self._apply(specs[int(i)])))

    # -- Bluetooth (BlueShark / BWM) ------------------------------------
    def _bt(self):
        if TR.Transport.BT not in self._model.transports:
            self.log.write(f"{self._model.label} has no Bluetooth.", T.WARN); return
        self.log.write("Freeing BT radio + scanning (~12s)…", T.WARN)
        self.app.run_async(self._bt_scan, self._bt_choose)

    def _bt_scan(self):
        freed = TR.free_bt_controller()   # stop P4wnP1/bluealsa if they hold it
        specs = TR.scan_bluetooth(model=self._model)
        return (freed, specs)

    def _bt_choose(self, result):
        freed, specs = result if isinstance(result, tuple) else ([], result)
        if freed:
            self.log.write(f"Freed BT: {', '.join(s.split('.')[0] for s in freed)}",
                           T.TEXT_DIM)
        items = [(str(i), s.label) for i, s in enumerate(specs)]
        saved = self.services.settings["bt_mac"]
        if saved:
            items.append(("saved", f"Saved: {saved}"))
        items.append(("manual", "Enter MAC…"))
        if not specs:
            self.log.write("Nothing found — checking the BT stack…", T.WARN)
            self.app.run_async(TR.bt_diagnostics, self._bt_diag)

        def make(m):
            return TR.make_bt(m, scheme=self._model.bt_scheme)

        def pick(i):
            if i == "manual":
                self.app.push(NameInput(self.app, "Module MAC:",
                              saved or "AA:BB:CC:DD:EE:FF",
                              lambda m: m and self._bt_pair_connect(make(m))))
            elif i == "saved":
                self._bt_pair_connect(make(saved))
            else:
                self._bt_pair_connect(specs[int(i)])
        self.app.push(Picker(self.app, "Bluetooth", items, pick))

    def _bt_diag(self, checks):
        all_ok = True
        for label, ok, detail in checks:
            col = T.GOOD if ok else T.BAD
            self.log.write(f"{'OK ' if ok else '! '}{label}: {detail}", col)
            all_ok = all_ok and ok
        if all_ok:
            self.log.write("Stack OK. Power the BWM, then rescan.", T.WARN)
            if self._model.bt_scheme == "ble":
                self.log.write("BWM advertises 'Proxmark5' (BLE, no PIN).", T.TEXT_DIM)
            else:
                self.log.write("Or enter the MAC by hand. PIN is 1234.", T.TEXT_DIM)

    def _bt_pair_connect(self, spec):
        if spec.mac:
            self.services.settings["bt_mac"] = spec.mac
        # BLE modules (PM5 BWM) need no pairing — the client connects directly.
        if not self._model.bt_pair or spec.port.startswith(("ble:", "/dev/")):
            if spec.port.startswith("ble:"):
                self.log.write("BLE: no pairing needed, connecting…", T.TEXT_DIM)
            self._apply(spec); return
        # Classic BlueShark (RDV4): pair with the PIN first.
        self.log.write(f"Pairing {spec.mac or spec.port} (PIN {self._model.bt_pin})…",
                       T.WARN)
        self.app.run_async(
            lambda: TR.pair_bluetooth(spec.mac or spec.port, pin=self._model.bt_pin),
            lambda pr: self._after_pair(spec, pr))

    def _after_pair(self, spec, pr):
        for ln in pr.log:
            self.log.write(ln, T.TEXT_DIM)
        if pr.ok:
            self.log.write("Paired/trusted. Connecting…", T.GOOD)
        else:
            self.log.write(pr.hint or "Pairing uncertain — trying anyway…", T.WARN)
        self._apply(spec)

    # -- WiFi / network --------------------------------------------------
    def _wifi(self):
        default = self.services.settings["tcp_host"]
        self.app.push(NameInput(self.app, "Remote pm3 host:port:", default,
                      self._wifi_apply))

    def _wifi_apply(self, host):
        if not host:
            return
        self.services.settings["tcp_host"] = host
        self.log.write("TCP needs a host bridging the Proxmark (ser2net/socat).",
                       T.TEXT_DIM)
        self._apply(TR.make_tcp(host))

    # -- connect / test / off -------------------------------------------
    def _apply(self, spec):
        self.log.write(f"Connecting {spec.label}…", T.WARN)

        def work():
            # For BLE, make sure nothing else holds the radio OR the device:
            #  - free the controller (P4wnP1/bluealsa), as the manual
            #    `systemctl stop P4wnP1` then `pm3 -p ble:…` did by hand;
            #  - release any BlueZ connection to the BWM so pm3 gets it
            #    exclusively (otherwise pm3: "Device or resource busy").
            if spec.port.startswith("ble:"):
                TR.free_bt_controller()
                TR.ble_release(spec.mac or spec.port.split(":", 1)[-1])
            return self.services.client.set_connection(spec)
        self.app.run_async(work, lambda r: self._done(spec, r))

    def _done(self, spec, res):
        if res.ok:
            self.log.write(f"Connected: {spec.label}", T.GOOD)
            self.services.settings["last_conn"] = spec.to_dict()
            # Pull a quick identity line so the user sees it's really talking.
            self.app.run_async(self.services.client.test, self._show_id)
        else:
            self.log.write(f"Failed: {res.error or 'no response'}", T.BAD)
            # Show the last couple of real pm3 output lines — the actual reason.
            for ln in reversed((res.raw or "").splitlines()):
                s = ln.strip()
                if s and not s.endswith("-->"):
                    self.log.write(s[:46], T.TEXT_DIM)
                    break
            self._diag(spec)

    def _show_id(self, res):
        for ln in (res.raw or "").splitlines():
            s = ln.strip()
            if any(k in s.lower() for k in ("proxmark", "os:", "hw:", "fpga",
                                            "uc:", "arm", "bootrom", "flash")):
                self.log.write(s[:46], T.TEXT)
        self._show_battery()

    def _show_battery(self):
        b = getattr(self.services.client, "last_battery", None) or {}
        if not b:
            return
        mv = b.get("mv"); pct = b.get("pct")
        parts = []
        if pct is not None: parts.append(f"{pct}%")
        if mv is not None: parts.append(f"{mv} mV")
        txt = "Battery: " + " / ".join(parts) if parts else "Battery low"
        if b.get("critical"):
            self.log.write(f"⚠ {txt} — CHARGE THE PROXMARK (RF unreliable)", T.BAD)
        else:
            col = T.WARN if (pct is not None and pct <= 20) else T.TEXT_DIM
            self.log.write(txt, col)

    def _diag(self, spec):
        t = spec.transport
        if t is TR.Transport.USB:
            self.log.write("Check: cable, 'ls /dev/ttyACM*', dialout group.", T.TEXT_DIM)
        elif t is TR.Transport.BT:
            self.log.write("Check: BlueShark powered, paired (PIN 1234), in range.",
                           T.TEXT_DIM)
        else:
            self.log.write("Check: host reachable, ser2net running, port open.",
                           T.TEXT_DIM)

    def _test(self):
        if self.services.client.mock:
            self.log.write("Simulator active (no hardware).", T.WARN); return
        self.log.write("Testing link (hw status)…", T.WARN)
        self.app.run_async(self.services.client.test, self._test_done)

    def _test_done(self, res):
        if res.ok:
            self.log.write("Link OK.", T.GOOD)
            self._show_id(res)
        else:
            self.log.write(f"No link: {res.error or 'no response'}", T.BAD)

    def _off(self):
        self.services.client.close()
        self.log.write("Disconnected.", T.TEXT_DIM)

    # -- draw ------------------------------------------------------------
    def draw(self, surf):
        draw.text(surf, "Connection", (8, 17), 11, T.CAT["sys"], bold=True)
        draw.text_clip(surf, self._model.label, (8, 30), T.W - 16, 10,
                       T.ACCENT, bold=True)
        c = self.services.client
        online = c.connected and not c.mock
        no_client = (not c.binary) and (not c.mock)
        draw.dot(surf, (12, 48), 3, T.GOOD if online else (T.WARN if c.mock else T.BAD))
        if c.mock:
            label = "Simulator (DEMO)"
        elif no_client:
            label = "No pm3 client installed"
        elif online:
            label = f"{c.spec.icon} · {c.spec.label}"
        elif c.spec:
            label = f"Not connected ({c.spec.icon})"
        else:
            label = "Not connected"
        draw.text_clip(surf, label, (20, 43), T.W - 30, 12,
                       T.BAD if no_client else T.TEXT, bold=True)
        self.log.draw(surf)
        self.bar.draw(surf)
        action_hints(surf, [("Z/C", "pick"), ("Enter", "go"), ("Esc", "back")])
