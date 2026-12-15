"""Settings — toggles, graphical."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ListMenu, action_hints
from .. import draw, theme as T

TOGGLES = [
    ("confirm_clone", "Confirm before writing a card"),
    ("confirm_wipe", "Confirm before wiping a card"),
    ("sound", "Beep on success"),
]


class SettingsScreen(Screen):
    title = "Settings"

    def __init__(self, app):
        super().__init__(app)
        self.menu = ListMenu((6, 19, T.W - 12, 60), row_h=16)
        self._refresh()

    def _refresh(self):
        rows = []
        for key, label in TOGGLES:
            on = bool(self.services.settings[key])
            rows.append((label, "ON" if on else "off", T.GOOD if on else T.STROKE))
        self.menu.set_items(rows)

    def on_action(self, a):
        if a == "up": self.menu.move(-1)
        elif a == "down": self.menu.move(1)
        elif a == "ok":
            key = TOGGLES[self.menu.selected()][0]
            self.services.settings[key] = not bool(self.services.settings[key])
            self._refresh()

    def draw(self, surf):
        draw.text(surf, "Settings", (8, 17), 11, T.CAT["sys"], bold=True)
        self.menu.draw(surf)
        c = self.services.client
        y = 86
        for line in (f"Backend: {'Simulator (DEMO)' if c.mock else c.backend_name}",
                     f"Data: {self.services.db.path.parent}",
                     f"Saved cards: {len(self.services.db)}"):
            draw.text_clip(surf, line, (8, y), T.W - 16, 10, T.TEXT_DIM); y += 12
        action_hints(surf, [("F/X", "pick"), ("Enter", "toggle"), ("Esc", "back")])
