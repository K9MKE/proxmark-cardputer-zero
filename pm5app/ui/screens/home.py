"""Home dashboard — graphical tile grid."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import TileGrid, action_hints
from .. import draw, theme as T

TILES = [
    ("lf",      "LF 125k",  "read/clone",  "rf"),
    ("hf",      "HF 13.56", "read/clone",  "rf"),
    ("mifare",  "MIFARE",   "key crack",   "attack"),
    ("classify","Assess",   "clone/crack", "attack"),
    ("tagdb",   "Tags",     "saved cards", "db"),
    ("sniff",   "Sniff",    "capture",     "attack"),
    ("wiegand", "Wiegand",  "FC/CN calc",  "tool"),
    ("ndef",    "NDEF",     "nfc data",    "tool"),
    ("tune",    "Tune",     "antenna",     "sys"),
    ("conn",    "Connect",  "usb/bt/wifi", "sys"),
    ("console", "Console",  "raw pm3",     "sys"),
    ("settings","Settings", "",            "sys"),
]

ROUTES = {
    "lf": ("band", "LFScreen"), "hf": ("band", "HFScreen"),
    "mifare": ("mifare", "MifareScreen"), "classify": ("classify", "ClassifyScreen"),
    "tagdb": ("tagdb", "TagDBScreen"), "sniff": ("sniff", "SniffScreen"),
    "wiegand": ("wiegand", "WiegandScreen"), "ndef": ("ndef", "NdefScreen"),
    "tune": ("tune", "TuneScreen"), "conn": ("connection", "ConnectionScreen"),
    "console": ("console", "ConsoleScreen"), "settings": ("settings", "SettingsScreen"),
}


class HomeScreen(Screen):
    title = "Home"

    def __init__(self, app):
        super().__init__(app)
        self.grid = TileGrid((6, 19, T.W - 12, T.H - 19 - 15), cols=3, rows=2)
        self.grid.set_tiles(TILES)

    def on_show(self):
        self.services.refresh_battery()

    def on_action(self, a):
        if a == "up": self.grid.move(0, -1)
        elif a == "down": self.grid.move(0, 1)
        elif a == "left":
            if self.grid.index % self.grid.per_page == 0 and self.grid.page > 0:
                self.grid.page -= 1; self.grid.index -= self.grid.per_page
            else:
                self.grid.move(-1, 0)
        elif a == "right":
            local = self.grid.index - self.grid.page * self.grid.per_page
            at_end = (local == self.grid.per_page - 1 or
                      self.grid.index == len(TILES) - 1)
            if local == self.grid.per_page - 1 and \
               (self.grid.page + 1) * self.grid.per_page < len(TILES):
                self.grid.page += 1; self.grid.index += 1
            else:
                self.grid.move(1, 0)
        elif a == "ok":
            self._open(self.grid.selected_key())
        elif a.startswith("num:"):
            n = int(a[4:]) - 1
            if 0 <= n < len(TILES):
                self.grid.index = n
                self.grid.page = n // self.grid.per_page
                self._open(TILES[n][0])

    def _open(self, key):
        mod, cls = ROUTES[key]
        module = __import__(f"pm5app.ui.screens.{mod}", fromlist=[cls])
        self.app.push(getattr(module, cls)(self.app))

    def draw(self, surf):
        draw.text(surf, "Proxmark 5", (8, 17), 11, T.TEXT_DIM)
        pages = (len(TILES) + self.grid.per_page - 1) // self.grid.per_page
        if pages > 1:
            for p in range(pages):
                c = T.ACCENT if p == self.grid.page else T.STROKE
                draw.dot(surf, (T.W - 40 + p * 8, 20), 2, c)
        self.grid.draw(surf)
        action_hints(surf, [("F/X/Z/C", "move"), ("Enter", "open")])
