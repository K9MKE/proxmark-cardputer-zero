"""NDEF / NFC reader + magic-card detect, graphical."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ActionBar, LogView, action_hints
from .. import draw, theme as T


class NdefScreen(Screen):
    title = "NDEF"

    def __init__(self, app):
        super().__init__(app)
        self.bar = ActionBar((6, T.H - 30, T.W - 12, 15),
                             [("read", "Read NDEF"), ("magic", "Magic?")])
        self.log = LogView((6, 19, T.W - 12, T.H - 19 - 32))
        self.log.write("Read NDEF records (URL/text) from NTAG/UL.", T.TEXT_DIM)

    def on_action(self, a):
        if a == "left": self.bar.move(-1)
        elif a == "right": self.bar.move(1)
        elif a == "ok":
            cur = self.bar.current()
            if cur == "read": self._run("hf mfu ndefread", "Reading NDEF…")
            else: self._run("hf 14a info", "Checking magic/gen card…")

    def _run(self, cmd, msg):
        self.log.write(msg, T.WARN)
        self.app.run_async(lambda: self.services.client.run(cmd), self._done)

    def _done(self, res):
        for line in res.raw.strip().splitlines()[-7:]:
            self.log.write("  " + line.strip(), T.TEXT_DIM)

    def draw(self, surf):
        draw.text(surf, "NDEF / NFC", (8, 17), 11, T.CAT["tool"], bold=True)
        self.log.draw(surf)
        self.bar.draw(surf)
        action_hints(surf, [("Z/C", "action"), ("Enter", "run"), ("Esc", "back")])
