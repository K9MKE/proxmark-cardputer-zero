"""Reusable read/clone/emulate flow for one RF band (LF or HF)."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, RichLog

from .base import BaseScreen
from .modals import Confirm, NameInput, Picker
from ..pm3 import commands as C
from ..pm3.models import Band, Tag, TECHS
from ..pm3.parsers import parse_lf_search, parse_hf_search


class BandScreen(BaseScreen):
    BAND = Band.LF
    SEARCH_CMD = C.LF_SEARCH
    TITLE_TXT = "LF 125 kHz"

    def __init__(self):
        super().__init__()
        self._last: Tag | None = None

    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="band"):
            yield RichLog(id="log", wrap=True, markup=True, highlight=False)
            with Horizontal(id="actions"):
                yield Button("Read [r]", id="read", variant="primary")
                yield Button("Save [s]", id="save", disabled=True)
                yield Button("Clone [c]", id="clone")
                yield Button("Emu [e]", id="emu")

    BINDINGS = [
        ("r", "read", "Read"), ("s", "save", "Save"),
        ("c", "clone", "Clone"), ("e", "emu", "Emulate"),
    ]

    def on_mount(self):
        super().on_mount()
        log = self.query_one("#log", RichLog)
        log.write(f"[b cyan]{self.TITLE_TXT}[/]")
        log.write("[dim]Place a tag on the antenna and press Read.[/]")

    # -- helpers -----------------------------------------------------------
    def _log(self, text: str):
        self.query_one("#log", RichLog).write(text)

    def _parse(self, raw: str) -> dict:
        return parse_lf_search(raw) if self.BAND == Band.LF else parse_hf_search(raw)

    def _band_tags(self) -> list[Tag]:
        return [t for t in self.services.db.tags if t.band == self.BAND]

    # -- actions -----------------------------------------------------------
    def action_read(self):
        self.set_busy(True)
        self._log("[yellow]Reading…[/]")
        self.run_worker(self._do_read, thread=True)

    def _do_read(self):
        res = self.services.client.run(self.SEARCH_CMD)
        self.app.call_from_thread(self._read_done, res)

    def _read_done(self, res):
        self.set_busy(False)
        parsed = self._parse(res.raw)
        tech = parsed.get("tech")
        if not tech or tech not in TECHS:
            self._log("[red]No known tag found.[/]")
            self._last = None
            self.query_one("#save", Button).disabled = True
            return
        info = TECHS[tech]
        uid = parsed.get("uid", "")
        self._last = Tag(name=f"{info.label} {uid[-4:]}".strip(), tech=tech,
                         uid=uid, data={k: v for k, v in parsed.items()
                                        if k not in ("tech", "uid")})
        self._log(f"[green]✓ {info.label}[/]  UID [b]{uid or '—'}[/]")
        for k, v in self._last.data.items():
            self._log(f"  [dim]{k}[/]: {v}")
        self.query_one("#save", Button).disabled = False

    def action_save(self):
        if not self._last:
            self._log("[red]Nothing to save — Read first.[/]")
            return
        def _named(name):
            if not name:
                return
            self._last.name = name
            self.services.db.add(self._last)
            self._log(f"[green]Saved “{name}” to Tag Database.[/]")
        self.app.push_screen(NameInput("Name this card:", self._last.name), _named)

    def action_clone(self):
        tags = self._band_tags()
        if not tags:
            self._log("[red]No saved cards for this band yet.[/]")
            return
        items = [(t.id, f"{t.name}  [{t.tech_label}]") for t in tags]
        def _picked(tid):
            if not tid:
                return
            tag = self.services.db.get(tid)
            cmd = C.clone_command(tag)
            if not cmd:
                self._log(f"[red]{tag.tech_label} can't be cloned "
                          f"(no writable carrier / missing dump).[/]")
                return
            self._confirm_then_run("Clone to a WRITABLE card now?", cmd,
                                   f"Cloning {tag.name}…")
        self.app.push_screen(Picker("Clone which card?", items), _picked)

    def action_emu(self):
        tags = self._band_tags()
        if not tags:
            self._log("[red]No saved cards for this band yet.[/]")
            return
        items = [(t.id, f"{t.name}  [{t.tech_label}]") for t in tags]
        def _picked(tid):
            if not tid:
                return
            tag = self.services.db.get(tid)
            cmd = C.emulate_command(tag)
            if not cmd:
                self._log(f"[red]{tag.tech_label} can't be emulated.[/]")
                return
            self._log(f"[yellow]Emulating {tag.name} — press PM button to stop.[/]")
            self.set_busy(True)
            self.run_worker(lambda: self._run_show(cmd), thread=True)
        self.app.push_screen(Picker("Emulate which card?", items), _picked)

    # -- shared runners ----------------------------------------------------
    def _confirm_then_run(self, question, cmd, busy_msg):
        if self.services.settings["confirm_clone"]:
            def _ans(ok):
                if ok:
                    self._log(f"[yellow]{busy_msg}[/]")
                    self.set_busy(True)
                    self.run_worker(lambda: self._run_show(cmd), thread=True)
                else:
                    self._log("[dim]Cancelled.[/]")
            self.app.push_screen(Confirm(question), _ans)
        else:
            self._log(f"[yellow]{busy_msg}[/]")
            self.set_busy(True)
            self.run_worker(lambda: self._run_show(cmd), thread=True)

    def _run_show(self, cmd):
        res = self.services.client.run(cmd)
        self.app.call_from_thread(self._show_result, res)

    def _show_result(self, res):
        self.set_busy(False)
        self._log(f"[dim]$ {res.command}[/]")
        for line in res.raw.strip().splitlines()[-6:]:
            self._log(f"  {line}")

    def on_button_pressed(self, e: Button.Pressed):
        getattr(self, f"action_{ {'read':'read','save':'save','clone':'clone','emu':'emu'}[e.button.id] }")()
