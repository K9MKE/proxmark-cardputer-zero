"""MIFARE attacks — autopwn / dictionary / save, graphical."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ActionBar, LogView, action_hints
from .. import draw, theme as T
from .modals import NameInput
from ...pm3 import commands as C
from ...pm3.parsers import parse_mf_keys, parse_hf_search
from ...pm3.models import Tag


class MifareScreen(Screen):
    title = "MIFARE"

    def __init__(self, app):
        super().__init__(app)
        self.bar = ActionBar((6, T.H - 30, T.W - 12, 15),
                             [("autopwn", "Autopwn"), ("dict", "Dict"), ("save", "Save")])
        self.log = LogView((6, 19, T.W - 12, T.H - 19 - 32))
        self.log.write("MIFARE Classic key recovery", T.CAT["attack"])
        self.log.write("Autopwn: nested+hardnested+darkside+dict", T.TEXT_DIM)
        self._dump = None
        self._uid = ""

    def on_action(self, a):
        if a == "left": self.bar.move(-1)
        elif a == "right": self.bar.move(1)
        elif a == "ok":
            cur = self.bar.current()
            if cur == "autopwn":
                self._run(C.autopwn_command("1k"), "Running autopwn…")
            elif cur == "dict":
                self._run("hf mf chk --1k -f mfc_default_keys", "Dictionary attack…")
            else:
                self._save()

    def _run(self, cmd, msg):
        self.log.write(msg, T.WARN)
        self.app.run_async(lambda: self.services.client.run(cmd, timeout=180), self._done)

    def _done(self, res):
        info = parse_mf_keys(res.raw)
        self.log.write(f"Keys found: {info['sectors_found']} sector(s)", T.GOOD)
        if info["keys"]:
            self.log.write("  " + "  ".join(info["keys"][:3]), T.TEXT_DIM)
        if info.get("dump"):
            self._dump = info["dump"]
            self.log.write(f"Dump: {info['dump']}", T.GOOD)
            idr = self.services.client.run(C.HF_SEARCH)
            self._uid = parse_hf_search(idr.raw).get("uid", "")

    def _save(self):
        if not self._dump:
            self.log.write("Run autopwn first.", T.BAD); return
        def done(name):
            if not name: return
            self.services.db.add(Tag(name=name, tech="mfc", uid=self._uid,
                                     data={"size": "1K"}, dump_path=self._dump))
            self.log.write(f"Saved '{name}'. Clone from HF.", T.GOOD)
        self.app.push(NameInput(self.app, "Name this card:", f"MFC {self._uid[-4:]}", done))

    def draw(self, surf):
        draw.text(surf, "MIFARE Attacks", (8, 17), 11, T.CAT["attack"], bold=True)
        self.log.draw(surf)
        self.bar.draw(surf)
        action_hints(surf, [("Z/C", "action"), ("Enter", "run"), ("Esc", "back")])
