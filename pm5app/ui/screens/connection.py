"""Connection manager — USB / Bluetooth / WiFi, graphical."""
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
                             [("usb", "USB"), ("bt", "BT"),
                              ("wifi", "WiFi"), ("dc", "Off")])
        self.log = LogView((6, 46, T.W - 12, T.H - 46 - 32))
        self.log.write("USB: autodetect. BT: BlueShark MAC.", T.TEXT_DIM)
        self.log.write("WiFi: remote Proxmark over TCP.", T.TEXT_DIM)

    def on_action(self, a):
        if a == "left": self.bar.move(-1)
        elif a == "right": self.bar.move(1)
        elif a == "ok":
            {"usb": self._usb, "bt": self._bt, "wifi": self._wifi,
             "dc": self._off}[self.bar.current()]()

    def _usb(self):
        specs = TR.discover_usb()
        if not specs:
            self.log.write("No USB device found.", T.BAD); return
        items = [(str(i), s.label) for i, s in enumerate(specs)]
        self.app.push(Picker(self.app, "USB device", items,
                             lambda i: self._apply(specs[int(i)])))

    def _bt(self):
        self.log.write("Scanning Bluetooth…", T.WARN)
        self.app.run_async(TR.scan_bluetooth, self._bt_choose)

    def _bt_choose(self, specs):
        items = [(str(i), s.label) for i, s in enumerate(specs)]
        items.append(("manual", "Enter MAC…"))
        def pick(i):
            if i == "manual":
                self.app.push(NameInput(self.app, "BlueShark MAC:", "",
                              lambda m: m and self._apply(TR.make_bt(m))))
            else:
                self._apply(specs[int(i)])
        self.app.push(Picker(self.app, "Bluetooth", items, pick))

    def _wifi(self):
        self.app.push(NameInput(self.app, "Host:port (remote pm3):",
                      "192.168.4.1:18888",
                      lambda h: h and self._apply(TR.make_tcp(h))))

    def _off(self):
        self.services.client.close()
        self.log.write("Disconnected.", T.TEXT_DIM)

    def _apply(self, spec):
        self.log.write(f"Connecting {spec.label}…", T.WARN)
        self.app.run_async(lambda: self.services.client.set_connection(spec),
                           lambda r: self._done(spec, r))

    def _done(self, spec, res):
        if res.ok:
            self.log.write(f"Connected: {spec.label}", T.GOOD)
        else:
            self.log.write(f"Failed: {res.error or 'no response'}", T.BAD)

    def draw(self, surf):
        draw.text(surf, "Connection", (8, 17), 11, T.CAT["sys"], bold=True)
        c = self.services.client
        online = c.connected
        draw.dot(surf, (12, 36), 3, T.GOOD if online else T.BAD)
        label = "Simulator (DEMO)" if c.mock else (c.spec.label if c.spec else "-")
        draw.text_clip(surf, label, (20, 31), T.W - 30, 12, T.TEXT, bold=True)
        self.log.draw(surf)
        self.bar.draw(surf)
        action_hints(surf, [("Z/C", "pick"), ("Enter", "go"), ("Esc", "back")])
