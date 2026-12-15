"""Sniff / trace capture for LF and HF."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, RichLog

from .base import BaseScreen
from ..pm3 import commands as C


class SniffScreen(BaseScreen):
    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="band"):
            yield RichLog(id="log", wrap=True, markup=True)
            with Horizontal(id="actions"):
                yield Button("LF sniff", id="lf", variant="primary")
                yield Button("HF sniff", id="hf", variant="primary")
                yield Button("Trace", id="trace")

    def on_mount(self):
        super().on_mount()
        self.query_one("#log", RichLog).write("[b cyan]Sniff / Trace[/]")
        self.query_one("#log", RichLog).write(
            "[dim]Capture reader↔tag traffic, then view the trace.[/]")

    def _log(self, t): self.query_one("#log", RichLog).write(t)

    def _run(self, cmd, msg):
        self.set_busy(True); self._log(f"[yellow]{msg}[/]")
        self.run_worker(lambda: self._do(cmd), thread=True)

    def _do(self, cmd):
        res = self.services.client.run(cmd, timeout=60)
        self.app.call_from_thread(self._done, res)

    def _done(self, res):
        self.set_busy(False)
        for line in res.raw.strip().splitlines()[-6:]:
            self._log(f"  {line}")

    def on_button_pressed(self, e: Button.Pressed):
        if e.button.id == "lf":
            self._run(C.sniff_command("LF"), "Sniffing LF…")
        elif e.button.id == "hf":
            self._run(C.sniff_command("HF"), "Sniffing HF…")
        else:
            self._run("trace list -t 14a", "Decoding trace…")
