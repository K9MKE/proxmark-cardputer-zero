"""Sniff / trace capture, graphical."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ActionBar, LogView, action_hints
from .. import draw, theme as T
from ...pm3 import commands as C


class SniffScreen(Screen):
    title = "Sniff"

    def __init__(self, app):
        super().__init__(app)
        self.bar = ActionBar((6, T.H - 30, T.W - 12, 15),
                             [("lf", "LF sniff"), ("hf", "HF sniff"), ("trace", "Trace")])
        self.log = LogView((6, 19, T.W - 12, T.H - 19 - 32))
        self.log.write("Capture reader<->tag traffic.", T.TEXT_DIM)

    def on_action(self, a):
        if a == "left": self.bar.move(-1)
        elif a == "right": self.bar.move(1)
        elif a == "ok":
            cur = self.bar.current()
            if cur == "lf": self._run(C.sniff_command("LF"), "Sniffing LF…")
            elif cur == "hf": self._run(C.sniff_command("HF"), "Sniffing HF…")
            else: self._run("trace list -t 14a", "Decoding trace…")

    def _run(self, cmd, msg):
        self.log.write(msg, T.WARN)
        self.app.run_async(lambda: self.services.client.run(cmd, timeout=60), self._done)

    def _done(self, res):
        for line in res.raw.strip().splitlines()[-6:]:
            self.log.write("  " + line.strip(), T.TEXT_DIM)

    def draw(self, surf):
        draw.text(surf, "Sniff / Trace", (8, 17), 11, T.CAT["attack"], bold=True)
        self.log.draw(surf)
        self.bar.draw(surf)
        action_hints(surf, [("Z/C", "action"), ("Enter", "run"), ("Esc", "back")])
