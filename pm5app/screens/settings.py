"""Settings — toggles backed by the Settings store."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Label, Switch, Static
from textual.containers import Horizontal

from .base import BaseScreen

TOGGLES = [
    ("confirm_clone", "Confirm before writing to a card"),
    ("confirm_wipe", "Confirm before wiping a card"),
    ("sound", "Beep on success"),
]


class SettingsScreen(BaseScreen):
    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="settings"):
            yield Label("[b cyan]Settings[/]")
            for key, label in TOGGLES:
                with Horizontal(classes="setrow"):
                    yield Switch(value=bool(self.services.settings[key]), id=f"sw_{key}")
                    yield Label(label)
            yield Static(id="info")

    def on_mount(self):
        super().on_mount()
        s = self.services
        self.query_one("#info", Static).update(
            f"[dim]Backend: {s.client.backend_name}\n"
            f"Data dir: {s.db.path.parent}\n"
            f"Saved cards: {len(s.db)}[/]")

    def on_switch_changed(self, e: Switch.Changed):
        key = e.switch.id.removeprefix("sw_")
        self.services.settings[key] = e.value
