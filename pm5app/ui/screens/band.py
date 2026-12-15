"""LF / HF read → save → clone → emulate, graphical."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ActionBar, LogView, action_hints
from .. import draw, theme as T
from .modals import Confirm, NameInput, Picker
from ...pm3 import commands as C
from ...pm3.models import Band, Tag, TECHS
from ...pm3.parsers import parse_lf_search, parse_hf_search


class BandScreen(Screen):
    BAND = Band.LF
    SEARCH = C.LF_SEARCH
    HEAD = "LF 125 kHz"
    ACCENT = T.CAT["rf"]

    def __init__(self, app):
        super().__init__(app)
        self.title = self.HEAD
        self.log = LogView((6, 19, T.W - 12, T.H - 19 - 22 - 13))
        self.bar = ActionBar((6, T.H - 30, T.W - 12, 15),
                             [("read", "Read"), ("save", "Save"),
                              ("clone", "Clone"), ("emu", "Emu")])
        self._last: Tag | None = None
        self.log.write(self.HEAD, self.ACCENT)
        self.log.write("Place a tag on the antenna, select Read.", T.TEXT_DIM)

    def on_action(self, a):
        if a == "left": self.bar.move(-1)
        elif a == "right": self.bar.move(1)
        elif a == "ok": self._do(self.bar.current())

    def _do(self, which):
        getattr(self, f"act_{which}")()

    # -- read --------------------------------------------------------------
    def act_read(self):
        self.log.write("Reading…", T.WARN)
        self.app.run_async(lambda: self.services.client.run(self.SEARCH),
                           self._read_done)

    def _read_done(self, res):
        parsed = (parse_lf_search if self.BAND == Band.LF else parse_hf_search)(res.raw)
        tech = parsed.get("tech")
        if not tech or tech not in TECHS:
            self.log.write("No known tag found.", T.BAD)
            self._last = None
            return
        info = TECHS[tech]
        uid = parsed.get("uid", "")
        self._last = Tag(name=f"{info.label} {uid[-4:]}".strip(), tech=tech, uid=uid,
                         data={k: v for k, v in parsed.items()
                               if k not in ("tech", "uid")})
        self.log.write(f"{info.label}   UID {uid or '-'}", T.GOOD)
        for k, v in self._last.data.items():
            self.log.write(f"  {k}: {v}", T.TEXT_DIM)

    # -- save --------------------------------------------------------------
    def act_save(self):
        if not self._last:
            self.log.write("Read a tag first.", T.BAD); return
        def done(name):
            if not name: return
            self._last.name = name
            self.services.db.add(self._last)
            self.log.write(f"Saved '{name}' to Tags.", T.GOOD)
        self.app.push(NameInput(self.app, "Name this card:", self._last.name, done))

    # -- clone / emulate ---------------------------------------------------
    def _band_tags(self):
        return [t for t in self.services.db.tags if t.band == self.BAND]

    def act_clone(self):
        tags = self._band_tags()
        if not tags:
            self.log.write("No saved cards for this band.", T.BAD); return
        items = [(t.id, f"{t.name}  [{t.tech_label}]") for t in tags]
        def pick(tid):
            tag = self.services.db.get(tid)
            cmd = C.clone_command(tag)
            if not cmd:
                self.log.write(f"{tag.tech_label}: can't clone.", T.BAD); return
            def go():
                self.log.write(f"Cloning {tag.name}…", T.WARN)
                self.app.run_async(lambda: self.services.client.run(cmd), self._show)
            if self.services.settings["confirm_clone"]:
                self.app.push(Confirm(self.app, "Write to a card now?", go))
            else:
                go()
        self.app.push(Picker(self.app, "Clone which?", items, pick))

    def act_emu(self):
        tags = self._band_tags()
        if not tags:
            self.log.write("No saved cards for this band.", T.BAD); return
        items = [(t.id, f"{t.name}  [{t.tech_label}]") for t in tags]
        def pick(tid):
            tag = self.services.db.get(tid)
            cmd = C.emulate_command(tag)
            if not cmd:
                self.log.write(f"{tag.tech_label}: can't emulate.", T.BAD); return
            self.log.write(f"Emulating {tag.name} (button to stop)", T.WARN)
            self.app.run_async(lambda: self.services.client.run(cmd), self._show)
        self.app.push(Picker(self.app, "Emulate which?", items, pick))

    def _show(self, res):
        for line in res.raw.strip().splitlines()[-4:]:
            self.log.write("  " + line.strip(), T.TEXT_DIM)

    def draw(self, surf):
        draw.text(surf, self.HEAD, (8, 17), 11, self.ACCENT, bold=True)
        self.log.draw(surf)
        self.bar.draw(surf)
        action_hints(surf, [("Z/C", "action"), ("Enter", "run"), ("Esc", "back")])


class LFScreen(BandScreen):
    BAND = Band.LF
    SEARCH = C.LF_SEARCH
    HEAD = "LF 125 kHz"
    ACCENT = T.CAT["rf"]


class HFScreen(BandScreen):
    BAND = Band.HF
    SEARCH = C.HF_SEARCH
    HEAD = "HF 13.56 MHz"
    ACCENT = T.CAT["rf"]
