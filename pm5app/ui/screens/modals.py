"""Modal overlay screens: text entry, list picker, yes/no confirm."""
from __future__ import annotations

import time

from ..gui import Screen
from ..widgets import ListMenu, action_hints
from .. import draw, theme as T


class NameInput(Screen):
    text_mode = True

    def __init__(self, app, prompt, default="", on_done=None):
        super().__init__(app)
        self.prompt = prompt
        self.value = default
        self.on_done = on_done

    def on_char(self, ch):
        if len(self.value) < 40:
            self.value += ch

    def on_action(self, a):
        if a == "del":
            self.value = self.value[:-1]
        elif a == "ok":
            cb = self.on_done
            self.app.pop()
            if cb:
                cb(self.value.strip())

    def draw(self, surf):
        draw.panel(surf, (16, 50, T.W - 32, 60), color=T.PANEL, radius=8,
                   stroke=T.ACCENT, stroke_w=2)
        draw.text_clip(surf, self.prompt, (26, 60), T.W - 52, 12, T.TEXT, bold=True)
        box = (26, 78, T.W - 52, 20)
        draw.panel(surf, box, color=T.BG_BOT, radius=4, stroke=T.STROKE)
        caret = "|" if int(time.time() * 2) % 2 else " "
        draw.text_clip(surf, self.value + caret, (32, 82), T.W - 64, 13, T.TEXT)
        action_hints(surf, [("Enter", "ok"), ("Bksp", "del"), ("Esc", "cancel")])


class Picker(Screen):
    def __init__(self, app, title, items, on_pick=None):
        """items: list of (id, label)."""
        super().__init__(app)
        self.title = title
        self._items = items
        self.on_pick = on_pick
        self.menu = ListMenu((16, 42, T.W - 32, T.H - 42 - 16))
        self.menu.set_items([(lbl, "", T.ACCENT) for _, lbl in items])

    def on_action(self, a):
        if a == "up": self.menu.move(-1)
        elif a == "down": self.menu.move(1)
        elif a == "ok":
            i = self.menu.selected()
            cb = self.on_pick
            self.app.pop()
            if cb and 0 <= i < len(self._items):
                cb(self._items[i][0])
        elif a.startswith("num:"):
            n = int(a[4:]) - 1
            if 0 <= n < len(self._items):
                cb = self.on_pick; self.app.pop()
                if cb: cb(self._items[n][0])

    def draw(self, surf):
        draw.panel(surf, (10, 34, T.W - 20, T.H - 34 - 14), color=T.PANEL,
                   radius=8, stroke=T.ACCENT, stroke_w=2)
        draw.text(surf, self.title, (18, 38), 12, T.ACCENT, bold=True)
        self.menu.draw(surf)
        action_hints(surf, [("F/X", "move"), ("Enter", "pick"), ("Esc", "back")])


class Confirm(Screen):
    def __init__(self, app, message, on_yes=None):
        super().__init__(app)
        self.message = message
        self.on_yes = on_yes
        self.sel = 0   # 0 = No, 1 = Yes (default No for safety)

    def on_action(self, a):
        if a in ("left", "right"):
            self.sel ^= 1
        elif a == "ok":
            cb = self.on_yes; yes = self.sel == 1
            self.app.pop()
            if yes and cb:
                cb()

    def draw(self, surf):
        draw.panel(surf, (20, 48, T.W - 40, 70), color=T.PANEL, radius=8,
                   stroke=T.WARN, stroke_w=2)
        draw.text_clip(surf, self.message, (30, 60), T.W - 60, 12, T.TEXT, bold=True)
        for i, (label, col) in enumerate([("No", T.TEXT_DIM), ("Yes", T.BAD)]):
            bx = 40 + i * 120
            sel = (i == self.sel)
            draw.panel(surf, (bx, 90, 100, 18),
                       color=T.PANEL_HI if sel else T.BG_BOT, radius=5,
                       stroke=col if sel else T.STROKE, stroke_w=2 if sel else 1)
            draw.text(surf, label, (bx + 50, 94), 13, col if sel else T.TEXT_DIM,
                      bold=sel, align="center")
        action_hints(surf, [("Z/C", "choose"), ("Enter", "ok")])
