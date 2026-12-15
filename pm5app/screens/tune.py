"""Antenna tuning / hardware check."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Button, RichLog

from .base import BaseScreen
from ..pm3 import commands as C
from ..pm3.parsers import parse_hw_tune, parse_version


class TuneScreen(BaseScreen):
    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="band"):
            yield RichLog(id="log", wrap=True, markup=True)
            yield Button("Run tune [t]", id="tune", variant="primary")

    BINDINGS = [("t", "tune", "Tune")]

    def on_mount(self):
        super().on_mount()
        self.query_one("#log", RichLog).write("[b cyan]Antenna & hardware[/]")
        self.set_busy(True)
        self.run_worker(self._ver, thread=True)

    def _log(self, t): self.query_one("#log", RichLog).write(t)

    def _ver(self):
        res = self.services.client.run(C.HW_VERSION)
        self.app.call_from_thread(self._ver_done, res)

    def _ver_done(self, res):
        self.set_busy(False)
        info = parse_version(res.raw)
        self._log(f"[green]Platform:[/] {info.get('platform','?')}  "
                  f"[dim]{info.get('firmware','')}[/]")

    def action_tune(self):
        self.set_busy(True)
        self._log("[yellow]Measuring… press PM button to stop.[/]")
        self.run_worker(self._do, thread=True)

    def _do(self):
        res = self.services.client.run(C.HW_TUNE, timeout=30)
        self.app.call_from_thread(self._done, res)

    def _done(self, res):
        self.set_busy(False)
        v = parse_hw_tune(res.raw)
        def bar(volts, good):
            n = min(int(volts / good * 10), 10)
            col = "green" if volts >= good * 0.6 else "yellow" if volts else "red"
            return f"[{col}]{'█'*n}{'░'*(10-n)}[/] {volts:.1f}V"
        if "lf_v" in v:
            self._log(f"LF {bar(v['lf_v'], 25)}")
        if "hf_v" in v:
            self._log(f"HF {bar(v['hf_v'], 45)}")
        if not v:
            self._log("[red]No readings parsed.[/]")

    def on_button_pressed(self, e):
        self.action_tune()
