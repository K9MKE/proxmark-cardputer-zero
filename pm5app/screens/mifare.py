"""MIFARE Classic attacks — key recovery, dump, and save-for-clone."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, RichLog

from .base import BaseScreen
from .modals import NameInput
from ..pm3 import commands as C
from ..pm3.parsers import parse_mf_keys, parse_hf_search
from ..pm3.models import Tag


class MifareScreen(BaseScreen):
    TITLE_TXT = "MIFARE Attacks"

    def __init__(self):
        super().__init__()
        self._dump_path = None
        self._uid = ""

    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="band"):
            yield RichLog(id="log", wrap=True, markup=True)
            with Horizontal(id="actions"):
                yield Button("Autopwn [a]", id="autopwn", variant="primary")
                yield Button("Dict [d]", id="dict")
                yield Button("Save [s]", id="save", disabled=True)

    BINDINGS = [("a", "autopwn", "Autopwn"), ("d", "dict", "Dictionary"),
                ("s", "save", "Save")]

    def on_mount(self):
        super().on_mount()
        log = self.query_one("#log", RichLog)
        log.write("[b cyan]MIFARE Classic key recovery[/]")
        log.write("[dim]Autopwn tries nested + hardnested + darkside + dict,[/]")
        log.write("[dim]recovers all keys, then dumps the card.[/]")

    def _log(self, t): self.query_one("#log", RichLog).write(t)

    def action_autopwn(self):
        self._run(C.autopwn_command("1k"), "Running autopwn — keep the card still…")

    def action_dict(self):
        self._run("hf mf chk --1k -f mfc_default_keys", "Trying default key dictionary…")

    def _run(self, cmd, msg):
        self.set_busy(True)
        self._log(f"[yellow]{msg}[/]")
        self.run_worker(lambda: self._do(cmd), thread=True)

    def _do(self, cmd):
        res = self.services.client.run(cmd, timeout=180)
        self.app.call_from_thread(self._done, res)

    def _done(self, res):
        self.set_busy(False)
        info = parse_mf_keys(res.raw)
        self._log(f"[green]Keys found: {info['sectors_found']} sector(s)[/]")
        uniq = info["keys"][:4]
        if uniq:
            self._log("[dim]" + "  ".join(uniq) + ("…" if len(info["keys"]) > 4 else "") + "[/]")
        if info.get("dump"):
            self._dump_path = info["dump"]
            self._log(f"[green]Dump saved: {info['dump']}[/]")
            self.query_one("#save", Button).disabled = False
        # Grab the UID so a saved card is emulatable.
        idr = self.services.client.run(C.HF_SEARCH)
        self._uid = parse_hf_search(idr.raw).get("uid", "")

    def action_save(self):
        if not self._dump_path:
            self._log("[red]Run autopwn first to produce a dump.[/]")
            return
        def _named(name):
            if not name:
                return
            tag = Tag(name=name, tech="mfc", uid=self._uid,
                      data={"size": "1K"}, dump_path=self._dump_path)
            self.services.db.add(tag)
            self._log(f"[green]Saved “{name}” — clone it from HF → Clone.[/]")
        self.app.push_screen(NameInput("Name this card:", f"MFC {self._uid[-4:]}"), _named)

    def on_button_pressed(self, e: Button.Pressed):
        {"autopwn": self.action_autopwn, "dict": self.action_dict,
         "save": self.action_save}[e.button.id]()
