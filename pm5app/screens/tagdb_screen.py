"""Tag Database — the saved-card 'slots' list, Chameleon-app style."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Label, ListItem, ListView, RichLog

from .base import BaseScreen
from .modals import Confirm, NameInput, Picker
from ..pm3 import commands as C
from ..config import DATA_DIR


class TagDBScreen(BaseScreen):
    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="tagdb"):
            yield ListView(id="tags")
            yield RichLog(id="log", wrap=True, markup=True, max_lines=4)
            with Horizontal(id="actions"):
                yield Button("Clone [c]", id="clone", variant="primary")
                yield Button("Emu [e]", id="emu")
                yield Button("Fav [f]", id="fav")
                yield Button("Del [x]", id="del", variant="error")
                yield Button("Export", id="export")

    BINDINGS = [("c", "clone", "Clone"), ("e", "emu", "Emulate"),
                ("f", "fav", "Favorite"), ("x", "delete", "Delete")]

    def on_mount(self):
        super().on_mount()
        self._refresh()

    def _refresh(self):
        lv = self.query_one("#tags", ListView)
        lv.clear()
        tags = self.services.db.tags
        if not tags:
            lv.append(ListItem(Label("[dim]No saved cards yet.[/]"), id="empty"))
            return
        for t in tags:
            star = "★" if t.favorite else " "
            band = t.band.value
            lv.append(ListItem(
                Label(f"{star} [b]{t.name}[/]  [dim]{band} {t.tech_label}[/]"),
                id=f"t_{t.id}"))
        lv.focus()

    def _selected_id(self):
        item = self.query_one("#tags", ListView).highlighted_child
        if item and item.id and item.id.startswith("t_"):
            return item.id.removeprefix("t_")
        return None

    def _log(self, t): self.query_one("#log", RichLog).write(t)

    def action_clone(self):
        tid = self._selected_id()
        if not tid:
            return
        tag = self.services.db.get(tid)
        cmd = C.clone_command(tag)
        if not cmd:
            self._log(f"[red]{tag.tech_label} can't be cloned.[/]")
            return
        def _ans(ok):
            if not ok:
                return
            self.set_busy(True); self._log(f"[yellow]Cloning {tag.name}…[/]")
            self.run_worker(lambda: self._run(cmd), thread=True)
        self.app.push_screen(Confirm(f"Clone {tag.name} to a writable card?"), _ans)

    def action_emu(self):
        tid = self._selected_id()
        if not tid:
            return
        tag = self.services.db.get(tid)
        cmd = C.emulate_command(tag)
        if not cmd:
            self._log(f"[red]{tag.tech_label} can't be emulated.[/]")
            return
        self.set_busy(True); self._log(f"[yellow]Emulating {tag.name}…[/]")
        self.run_worker(lambda: self._run(cmd), thread=True)

    def action_fav(self):
        tid = self._selected_id()
        if tid:
            self.services.db.toggle_favorite(tid)
            self._refresh()

    def action_delete(self):
        tid = self._selected_id()
        if not tid:
            return
        tag = self.services.db.get(tid)
        def _ans(ok):
            if ok:
                self.services.db.remove(tid)
                self._log(f"[dim]Deleted {tag.name}.[/]")
                self._refresh()
        self.app.push_screen(Confirm(f"Delete {tag.name}?"), _ans)

    def _run(self, cmd):
        res = self.services.client.run(cmd)
        self.app.call_from_thread(self._done, res)

    def _done(self, res):
        self.set_busy(False)
        for line in res.raw.strip().splitlines()[-3:]:
            self._log(f"[dim]{line}[/]")

    def on_button_pressed(self, e: Button.Pressed):
        if e.button.id == "export":
            path = DATA_DIR / "tags_export.json"
            n = self.services.db.export_to(path)
            self._log(f"[green]Exported {n} cards → {path}[/]")
            return
        {"clone": self.action_clone, "emu": self.action_emu,
         "fav": self.action_fav, "del": self.action_delete}[e.button.id]()
