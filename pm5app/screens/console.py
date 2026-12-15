"""Raw pm3 command console for power users."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Input, RichLog

from .base import BaseScreen


class ConsoleScreen(BaseScreen):
    def __init__(self):
        super().__init__()
        self._history: list[str] = []
        self._hpos = 0

    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="console"):
            yield RichLog(id="log", wrap=True, markup=False, highlight=True)
            yield Input(placeholder="pm3 command, e.g. hf search", id="cmd")

    BINDINGS = [("up", "hist(-1)", "Prev"), ("down", "hist(1)", "Next")]

    def on_mount(self):
        super().on_mount()
        self.query_one("#log", RichLog).write("pm3 raw console — type a command, Enter to run.")
        self.query_one(Input).focus()

    def on_input_submitted(self, e: Input.Submitted):
        cmd = e.value.strip()
        if not cmd:
            return
        self._history.append(cmd); self._hpos = len(self._history)
        self.query_one("#log", RichLog).write(f"[usb] pm3 --> {cmd}")
        self.query_one(Input).value = ""
        self.set_busy(True)
        self.run_worker(lambda: self._do(cmd), thread=True)

    def _do(self, cmd):
        res = self.services.client.run(cmd, timeout=120)
        self.app.call_from_thread(self._done, res)

    def _done(self, res):
        self.set_busy(False)
        log = self.query_one("#log", RichLog)
        for line in res.raw.rstrip().splitlines():
            log.write(line)

    def action_hist(self, delta: int):
        if not self._history:
            return
        self._hpos = max(0, min(len(self._history) - 1, self._hpos + delta))
        self.query_one(Input).value = self._history[self._hpos]
