"""Tag Database — saved 'slots', graphical."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import ActionBar, ListMenu, action_hints
from .. import draw, theme as T
from .modals import Confirm
from ...pm3 import commands as C


class TagDBScreen(Screen):
    title = "Tags"

    def __init__(self, app):
        super().__init__(app)
        self.menu = ListMenu((6, 19, T.W - 12, T.H - 19 - 32))
        self.bar = ActionBar((6, T.H - 30, T.W - 12, 15),
                             [("clone", "Clone"), ("emu", "Emu"),
                              ("fav", "Fav"), ("del", "Del")])
        self.focus = "list"   # list | bar
        self.msg = ""
        self._refresh()

    def _refresh(self):
        rows = []
        for t in self.services.db.tags:
            star = "* " if t.favorite else ""
            rows.append((f"{star}{t.name}", f"{t.band.value} {t.tech_label}",
                         T.CAT["db"]))
        self.menu.set_items(rows)

    def _sel_tag(self):
        i = self.menu.selected()
        tags = self.services.db.tags
        return tags[i] if 0 <= i < len(tags) else None

    def on_action(self, a):
        if a == "up":
            if self.focus == "list": self.menu.move(-1)
        elif a == "down":
            if self.focus == "list": self.menu.move(1)
        elif a == "left":
            if self.focus == "bar": self.bar.move(-1)
        elif a == "right":
            if self.focus == "bar": self.bar.move(1)
        elif a == "ok":
            if self.focus == "list":
                self.focus = "bar"
            else:
                self._run(self.bar.current())

    def _run(self, which):
        tag = self._sel_tag()
        if not tag:
            self.msg = "No card selected."; return
        if which == "fav":
            self.services.db.toggle_favorite(tag.id); self._refresh(); return
        if which == "del":
            def go():
                self.services.db.remove(tag.id); self._refresh()
                self.msg = f"Deleted {tag.name}."
            self.app.push(Confirm(self.app, f"Delete {tag.name}?", go)); return
        cmd = C.clone_command(tag) if which == "clone" else C.emulate_command(tag)
        if not cmd:
            self.msg = f"{tag.tech_label}: can't {which}."; return
        if which == "clone":
            def go():
                self.msg = f"Cloning {tag.name}…"
                self.app.run_async(lambda: self.services.client.run(cmd), self._done)
            self.app.push(Confirm(self.app, f"Clone {tag.name} to a card?", go))
        else:
            self.msg = f"Emulating {tag.name}…"
            self.app.run_async(lambda: self.services.client.run(cmd), self._done)

    def _done(self, res):
        self.msg = res.raw.strip().splitlines()[-1][:48] if res.raw.strip() else "done"

    def draw(self, surf):
        draw.text(surf, "Tag Database", (8, 17), 11, T.CAT["db"], bold=True)
        n = len(self.services.db.tags)
        draw.text(surf, f"{n} cards", (T.W - 8, 17), 10, T.TEXT_DIM, align="right")
        if not self.services.db.tags:
            draw.text(surf, "No saved cards yet.", (T.W // 2, 70), 12,
                      T.TEXT_DIM, align="center")
        else:
            self.menu.draw(surf)
        if self.msg:
            draw.text_clip(surf, self.msg, (8, T.H - 44), T.W - 16, 10, T.WARN)
        self.bar.draw(surf)
        hint = [("F/X", "pick"), ("Enter", "actions")] if self.focus == "list" \
            else [("Z/C", "action"), ("Enter", "run")]
        action_hints(surf, hint + [("Esc", "back")])
