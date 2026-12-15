"""Raw pm3 console, graphical."""
from __future__ import annotations

import time

from ..gui import Screen
from ..widgets import LogView, action_hints
from .. import draw, theme as T


class ConsoleScreen(Screen):
    title = "Console"
    text_mode = True

    def __init__(self, app):
        super().__init__(app)
        self.value = ""
        self.log = LogView((6, 19, T.W - 12, T.H - 19 - 36))
        self.log.write("pm3 raw console — type a command, Enter.", T.TEXT_DIM)

    def on_char(self, ch):
        if len(self.value) < 48:
            self.value += ch

    def on_action(self, a):
        if a == "del":
            self.value = self.value[:-1]
        elif a == "ok" and self.value.strip():
            cmd = self.value.strip(); self.value = ""
            self.log.write(f"pm3> {cmd}", T.ACCENT)
            self.app.run_async(lambda: self.services.client.run(cmd, timeout=120),
                               self._done)

    def _done(self, res):
        for line in res.raw.rstrip().splitlines():
            self.log.write(line, T.TEXT)

    def draw(self, surf):
        draw.text(surf, "Raw Console", (8, 17), 11, T.CAT["sys"], bold=True)
        self.log.draw(surf)
        box = (6, T.H - 32, T.W - 12, 18)
        draw.panel(surf, box, color=T.BG_BOT, radius=4, stroke=T.ACCENT)
        caret = "|" if int(time.time() * 2) % 2 else " "
        draw.text_clip(surf, "pm3> " + self.value + caret, (12, T.H - 28),
                       T.W - 24, 12, T.TEXT)
        action_hints(surf, [("type", "command"), ("Enter", "run"), ("Esc", "back")])
