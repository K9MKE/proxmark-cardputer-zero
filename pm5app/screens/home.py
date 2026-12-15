"""Home dashboard — graphic tile grid with a field/connection strip."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Grid, Vertical
from textual.widgets import Static

from .base import BaseScreen
from ..widgets.tile import Tile

# key, title, sublabel, colour-variant
TILES = [
    ("lf",      "LF 125k",   "read/clone",  "rf"),
    ("hf",      "HF 13.56",  "read/clone",  "rf"),
    ("mifare",  "MIFARE",    "key recovery","attack"),
    ("classify","Assess",    "clone/crack", "attack"),
    ("tagdb",   "Tags",      "saved cards", "db"),
    ("sniff",   "Sniff",     "capture",     "attack"),
    ("wiegand", "Wiegand",   "FC/CN calc",  "tool"),
    ("ndef",    "NDEF",      "nfc data",    "tool"),
    ("tune",    "Tune",      "antenna",     "sys"),
    ("conn",    "Connect",   "usb/bt/wifi", "sys"),
    ("console", "Console",   "raw pm3",     "sys"),
    ("settings","Settings",  "",            "sys"),
]

ROUTES = {
    "lf": ("lf", "LFScreen"), "hf": ("hf", "HFScreen"),
    "mifare": ("mifare", "MifareScreen"), "classify": ("classify", "ClassifyScreen"),
    "tagdb": ("tagdb_screen", "TagDBScreen"), "sniff": ("sniff", "SniffScreen"),
    "wiegand": ("wiegand", "WiegandScreen"), "ndef": ("ndef", "NdefScreen"),
    "tune": ("tune", "TuneScreen"), "conn": ("connection", "ConnectionScreen"),
    "console": ("console", "ConsoleScreen"), "settings": ("settings", "SettingsScreen"),
}


class HomeScreen(BaseScreen):
    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="home"):
            yield Static(id="fieldstrip")
            with Grid(id="tiles"):
                for key, title, sub, variant in TILES:
                    yield Tile(key, title, sub, variant)

    def on_mount(self):
        super().on_mount()
        self.services.refresh_battery()
        self.sync_status()
        self._field_strip()
        try:
            self.query(Tile).first().focus()
        except Exception:  # noqa: BLE001
            pass

    def _field_strip(self):
        c = self.services.client
        conn = "[green]● online[/]" if c.connected else "[red]● offline[/]"
        name = "SIM" if c.mock else c.backend_name
        # Field detector dots (the PM5 has LF/HF field LEDs).
        lf = "[green]LF[/]" if "LF" in self.services.field else "[dim]LF[/]"
        hf = "[green]HF[/]" if "HF" in self.services.field else "[dim]HF[/]"
        self.query_one("#fieldstrip", Static).update(
            f"{conn} [dim]{name}[/]   field {lf} {hf}   [dim]bat {self.services.battery}%[/]")

    def on_button_pressed(self, e) -> None:
        key = getattr(e.button, "tile_key", None)
        if key:
            self._route(key)

    def _route(self, key: str) -> None:
        mod, cls = ROUTES[key]
        module = __import__(f"pm5app.screens.{mod}", fromlist=[cls])
        self.app.push_screen(getattr(module, cls)())
