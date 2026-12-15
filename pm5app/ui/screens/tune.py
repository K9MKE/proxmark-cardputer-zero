"""Antenna tuning / hardware check, graphical voltage bars."""
from __future__ import annotations

import pygame

from ..gui import Screen
from ..widgets import ActionBar, action_hints
from .. import draw, theme as T
from ...pm3 import commands as C
from ...pm3.parsers import parse_hw_tune, parse_version


class TuneScreen(Screen):
    title = "Tune"

    def __init__(self, app):
        super().__init__(app)
        self.bar = ActionBar((6, T.H - 30, T.W - 12, 15), [("tune", "Run tune")])
        self.v = {}
        self.info = {}
        self.msg = "Press Run tune."
        self.app.run_async(lambda: self.services.client.run(C.HW_VERSION), self._ver)

    def _ver(self, res):
        self.info = parse_version(res.raw)

    def on_action(self, a):
        if a == "ok":
            self.msg = "Measuring… (button to stop)"
            self.app.run_async(lambda: self.services.client.run(C.HW_TUNE, timeout=30),
                               self._done)

    def _done(self, res):
        self.v = parse_hw_tune(res.raw)
        self.msg = "Done." if self.v else "No readings."

    def _bar(self, surf, label, y, volts, good):
        draw.text(surf, label, (8, y), 12, T.TEXT_DIM)
        bx, bw = 40, T.W - 40 - 60
        draw.panel(surf, (bx, y, bw, 12), color=T.PANEL_HI, radius=3)
        frac = max(0.0, min(1.0, volts / (good * 1.5))) if volts else 0
        col = T.GOOD if volts >= good * 0.6 else (T.WARN if volts else T.BAD)
        if frac:
            pygame.draw.rect(surf, col, (bx, y, int(bw * frac), 12), border_radius=3)
        draw.text(surf, f"{volts:.1f}V" if volts else "-", (T.W - 8, y), 12,
                  col, True, align="right")

    def draw(self, surf):
        draw.text(surf, "Antenna & Hardware", (8, 17), 13, T.CAT["sys"], bold=True)
        draw.text(surf, f"{self.info.get('platform','?')}  {self.info.get('firmware','')}",
                  (8, 33), 10, T.TEXT_DIM)
        self._bar(surf, "LF", 52, self.v.get("lf_v", 0), 25)
        self._bar(surf, "HF", 70, self.v.get("hf_v", 0), 45)
        draw.text(surf, self.msg, (8, 92), 11, T.TEXT)
        self.bar.draw(surf)
        action_hints(surf, [("Enter", "tune"), ("Esc", "back")])
