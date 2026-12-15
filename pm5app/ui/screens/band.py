"""LF / HF read → save → clone → emulate, graphical."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ActionBar, LogView, action_hints
from .. import draw, theme as T
from .modals import Confirm, NameInput, Picker
from ...pm3 import commands as C
from ...pm3.models import Band, Tag, TECHS
from ...pm3.parsers import parse_lf_search, parse_hf_search, strip_ansi
from ...config import log as _log

# Lines worth showing from a raw read when the parser can't name the tag.
import re as _re
_SALIENT = _re.compile(r"\b(UID|ID|FC|CN|SAK|ATQA|found|valid|format|"
                       r"facility|card|block|key|type|chip|raw)\b", _re.I)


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
                           self._read_done, label=f"{self.HEAD} read")

    def _read_done(self, res):
        _log(f"{self.SEARCH} ->\n{strip_ansi(res.raw)}")
        if res.error:
            self.log.write(f"Read failed: {res.error}", T.BAD)
            self._last = None
            return
        parsed = (parse_lf_search if self.BAND == Band.LF else parse_hf_search)(res.raw)
        tech = parsed.get("tech")
        if not tech or tech not in TECHS:
            self.log.write("No tag identified. Device said:", T.WARN)
            self._show_salient(res.raw)
            self._last = None
            return
        info = TECHS[tech]
        uid = parsed.get("uid", "")
        self._last = Tag(name=f"{info.label} {uid[-4:]}".strip(), tech=tech, uid=uid,
                         data={k: v for k, v in parsed.items()
                               if k not in ("tech", "uid")})
        self.log.write(f"✓ {info.label}", T.GOOD)
        self.log.write(f"  UID: {uid or '-'}", T.TEXT)
        for k, v in self._last.data.items():
            self.log.write(f"  {k}: {v}", T.TEXT_DIM)
        self.log.write("Save to keep / Clone to a blank.", T.TEXT_DIM)

    def _show_salient(self, raw):
        """Show the informative lines from a raw read the parser didn't name."""
        shown = 0
        for ln in strip_ansi(raw).splitlines():
            s = ln.strip(" []#=+-\t")
            if s and _SALIENT.search(s) and shown < 6:
                self.log.write(f"  {s[:44]}", T.TEXT_DIM)
                shown += 1
        if not shown:
            self.log.write("  (nothing readable — reposition the card)", T.TEXT_DIM)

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
                self.app.run_async(lambda: self.services.client.run(cmd),
                                   self._show, label="Cloning")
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
            self.app.run_async(lambda: self.services.client.run(cmd),
                               self._show, label="Emulating")
        self.app.push(Picker(self.app, "Emulate which?", items, pick))

    def _show(self, res):
        _log(f"result ok={res.ok} err={res.error}:\n{strip_ansi(res.raw)}")
        if res.error:
            self.log.write(f"Failed: {res.error}", T.BAD); return
        lines = [l.strip() for l in strip_ansi(res.raw).splitlines() if l.strip()]
        for line in lines[-4:]:
            self.log.write("  " + line[:44], T.TEXT_DIM)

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
