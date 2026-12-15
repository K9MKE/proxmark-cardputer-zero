"""Card security assessment — graphical clone/crack difficulty meters."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ActionBar, LogView, action_hints
from .. import draw, theme as T
from .modals import Picker
from ...pm3 import commands as C
from ...pm3.classify import assess
from ...pm3.parsers import parse_lf_search, parse_hf_search


class ClassifyScreen(Screen):
    title = "Assess"

    def __init__(self, app):
        super().__init__(app)
        self.bar = ActionBar((6, T.H - 30, T.W - 12, 15),
                             [("lf", "Scan LF"), ("hf", "Scan HF"), ("saved", "Saved")])
        self.log = LogView((6, 86, T.W - 12, T.H - 86 - 32))
        self.a = None
        self.head = "Scan a card or pick a saved one."

    def on_action(self, act):
        if act == "left": self.bar.move(-1)
        elif act == "right": self.bar.move(1)
        elif act == "ok":
            cur = self.bar.current()
            if cur == "lf": self._scan(C.LF_SEARCH, "LF")
            elif cur == "hf": self._scan(C.HF_SEARCH, "HF")
            else: self._saved()

    def _scan(self, cmd, band):
        self.head = f"Scanning {band}…"
        self.app.run_async(lambda: self.services.client.run(cmd),
                           lambda r: self._show_raw(r, band))

    def _show_raw(self, res, band):
        parsed = (parse_lf_search if band == "LF" else parse_hf_search)(res.raw)
        self._apply(parsed, has_dump=False)

    def _saved(self):
        tags = self.services.db.tags
        if not tags:
            self.head = "No saved cards."; return
        items = [(t.id, f"{t.name} [{t.tech_label}]") for t in tags]
        def pick(tid):
            t = self.services.db.get(tid)
            p = dict(t.data); p["tech"] = t.tech; p["uid"] = t.uid
            self._apply(p, has_dump=bool(t.dump_path))
        self.app.push(Picker(self.app, "Assess which?", items, pick))

    def _apply(self, parsed, has_dump):
        tech = parsed.get("tech")
        if not tech:
            self.head = "No known tag found."; self.a = None; return
        self.a = assess(tech, {k: v for k, v in parsed.items()
                               if k not in ("tech", "uid")}, has_dump=has_dump)
        self.head = self.a.headline
        self.log.clear()
        if parsed.get("uid"):
            self.log.write(f"UID {parsed['uid']}", T.TEXT_DIM)
        self.log.write(f"Carrier: {self.a.profile.carrier}", T.TEXT_DIM)
        self.log.write("Attacks: " + ", ".join(self.a.profile.attacks), T.TEXT_DIM)
        for r in self.a.reasons:
            self.log.write("- " + r, T.WARN)

    def draw(self, surf):
        p = self.a.profile if self.a else None
        title = p.name if p else "Card Security Assessment"
        draw.text(surf, title, (8, 18), 14, T.CAT["attack"], bold=True)
        if p:
            draw.text(surf, f"{p.band} · {p.crypto}", (8, 33), 11, T.TEXT_DIM)
        draw.text_clip(surf, self.head, (8, 46), T.W - 16, 12, T.TEXT, bold=True)
        # meters
        draw.meter(surf, "Clone", self.a.clone if self.a else 0, (8, 60, T.W - 16, 12))
        draw.meter(surf, "Crack", self.a.crack if self.a else 0, (8, 73, T.W - 16, 12))
        self.log.draw(surf)
        action_hints(surf, [("Z/C", "action"), ("Enter", "scan"), ("Esc", "back")])
