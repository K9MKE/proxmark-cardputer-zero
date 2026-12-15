"""Shared screen scaffolding: status bar on top, Esc to go back."""
from __future__ import annotations

from textual.screen import Screen

from ..widgets.header import StatusBar


class BaseScreen(Screen):
    """All app screens inherit this to get the status bar + services access."""

    @property
    def services(self):
        return self.app.services

    def make_status(self) -> StatusBar:
        bar = StatusBar(id="statusbar")
        return bar

    def on_mount(self) -> None:
        self.sync_status()

    def sync_status(self) -> None:
        try:
            bar = self.query_one("#statusbar", StatusBar)
        except Exception:  # noqa: BLE001 - not every screen has one
            return
        bar.device = self.services.client.backend_name
        bar.battery = self.services.battery
        bar.field = self.services.field

    def set_busy(self, busy: bool) -> None:
        try:
            self.query_one("#statusbar", StatusBar).busy = busy
        except Exception:  # noqa: BLE001
            pass
