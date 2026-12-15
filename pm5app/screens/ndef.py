"""NDEF / NFC data reader — read URLs, text and records from HF tags."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, RichLog

from .base import BaseScreen


class NdefScreen(BaseScreen):
    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="band"):
            yield RichLog(id="log", wrap=True, markup=True)
            with Horizontal(id="actions"):
                yield Button("Read NDEF [r]", id="read", variant="primary")
                yield Button("Magic? [m]", id="magic")

    BINDINGS = [("r", "read", "Read NDEF"), ("m", "magic", "Magic detect")]

    def on_mount(self):
        super().on_mount()
        self.query_one("#log", RichLog).write("[b cyan]NDEF / NFC reader[/]")
        self.query_one("#log", RichLog).write(
            "[dim]Reads NDEF records (URLs, text) from NTAG/Ultralight.[/]")

    def _log(self, t): self.query_one("#log", RichLog).write(t)

    def action_read(self):
        self._run("hf mfu ndefread", "Reading NDEF…")

    def action_magic(self):
        self._run("hf 14a info", "Checking for magic/gen card…")

    def _run(self, cmd, msg):
        self.set_busy(True); self._log(f"[yellow]{msg}[/]")
        self.run_worker(lambda: self._do(cmd), thread=True)

    def _do(self, cmd):
        res = self.services.client.run(cmd)
        self.app.call_from_thread(self._done, res)

    def _done(self, res):
        self.set_busy(False)
        for line in res.raw.strip().splitlines()[-8:]:
            self._log(f"  {line}")

    def on_button_pressed(self, e: Button.Pressed):
        {"read": self.action_read, "magic": self.action_magic}[e.button.id]()
