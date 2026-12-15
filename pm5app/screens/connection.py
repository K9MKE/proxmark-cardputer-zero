"""Connection manager — pick USB, Bluetooth, or WiFi/network transport."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, RichLog, Static

from .base import BaseScreen
from .modals import NameInput, Picker
from ..pm3 import transport as T


class ConnectionScreen(BaseScreen):
    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="conn"):
            yield Static(id="cur")
            yield RichLog(id="clog", wrap=True, markup=True, max_lines=8)
            with Horizontal(id="actions"):
                yield Button("USB [u]", id="usb", variant="primary")
                yield Button("BT [b]", id="bt", variant="primary")
                yield Button("WiFi [w]", id="wifi", variant="primary")
                yield Button("Disconnect", id="dc", variant="error")

    BINDINGS = [("u", "usb", "USB"), ("b", "bt", "Bluetooth"), ("w", "wifi", "WiFi")]

    def on_mount(self):
        super().on_mount()
        self._refresh_current()
        self.query_one("#clog", RichLog).write(
            "[dim]USB: autodetect ttyACM/ttyUSB. "
            "BT: BlueShark add-on. WiFi: remote Proxmark over TCP.[/]")

    def _refresh_current(self):
        c = self.services.client
        spec = c.spec
        state = "[green]● connected[/]" if c.connected else "[red]● offline[/]"
        label = "Simulator" if c.mock else (spec.label if spec else "—")
        self.query_one("#cur", Static).update(f"[b]Current:[/] {label}  {state}")
        self.sync_status()

    def _log(self, t): self.query_one("#clog", RichLog).write(t)

    # -- USB ---------------------------------------------------------------
    def action_usb(self):
        specs = T.discover_usb()
        if not specs:
            self._log("[red]No USB serial device found. Plug in the Proxmark.[/]")
            return
        items = [(str(i), s.label) for i, s in enumerate(specs)]
        def _picked(i):
            if i is None:
                return
            self._apply(specs[int(i)])
        self.app.push_screen(Picker("USB device", items), _picked)

    # -- Bluetooth ---------------------------------------------------------
    def action_bt(self):
        self._log("[yellow]Scanning Bluetooth… (or enter a MAC)[/]")
        self.run_worker(self._bt_scan, thread=True)

    def _bt_scan(self):
        specs = T.scan_bluetooth()
        self.app.call_from_thread(self._bt_choose, specs)

    def _bt_choose(self, specs):
        items = [(str(i), s.label) for i, s in enumerate(specs)]
        items.append(("manual", "✎ Enter MAC manually…"))
        def _picked(i):
            if i is None:
                return
            if i == "manual":
                self._bt_manual()
            else:
                self._apply(specs[int(i)])
        self.app.push_screen(Picker("Bluetooth device", items), _picked)

    def _bt_manual(self):
        def _got(mac):
            if mac:
                self._apply(T.make_bt(mac))
        self.app.push_screen(NameInput("BlueShark MAC (AA:BB:CC:DD:EE:FF):"), _got)

    # -- WiFi / TCP --------------------------------------------------------
    def action_wifi(self):
        def _got(host):
            if host:
                self._apply(T.make_tcp(host))
        self.app.push_screen(
            NameInput("Host or host:port  (remote Proxmark over TCP):",
                      "192.168.4.1:18888"), _got)

    # -- apply -------------------------------------------------------------
    def _apply(self, spec):
        self._log(f"[yellow]Connecting to {spec.label}…[/]")
        self.set_busy(True)
        self.run_worker(lambda: self._connect(spec), thread=True)

    def _connect(self, spec):
        res = self.services.client.set_connection(spec)
        self.app.call_from_thread(self._connected, spec, res)

    def _connected(self, spec, res):
        self.set_busy(False)
        if res.ok:
            self._log(f"[green]✓ {spec.label}[/]")
        else:
            self._log(f"[red]Failed: {res.error or 'no response'}[/]")
        self._refresh_current()

    def on_button_pressed(self, e: Button.Pressed):
        if e.button.id == "dc":
            self.services.client.close()
            self._log("[dim]Disconnected.[/]")
            self._refresh_current()
            return
        {"usb": self.action_usb, "bt": self.action_bt,
         "wifi": self.action_wifi}[e.button.id]()
