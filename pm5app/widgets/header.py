"""Compact top status bar — tuned for the 320x170 screen (~40 cols)."""
from __future__ import annotations

from textual.reactive import reactive
from textual.widgets import Static


class StatusBar(Static):
    """One-line status: device, RF field, battery."""

    device = reactive("…")
    field = reactive("")          # e.g. "LF HF" when a field is detected
    battery = reactive(100)
    busy = reactive(False)

    def render(self) -> str:
        bolt = "[yellow]*[/]" if self.busy else " "
        dev = self.device
        # Keep it short; the bar is only ~40 chars wide.
        fld = f" [b]{self.field}[/]" if self.field else ""
        batt = f"{self.battery}%"
        left = f"[b cyan]PM5[/] [dim]|[/] {dev}{fld}"
        return f"{left} {bolt}[dim]|[/] {batt}"
