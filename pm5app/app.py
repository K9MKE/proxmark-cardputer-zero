"""ProxApp — the Textual application that ties everything together."""
from __future__ import annotations

import os
from pathlib import Path

from textual.app import App

from . import config
from .db.tagdb import TagDB
from .pm3.client import PM3Client


class Services:
    """Shared singletons handed to every screen."""

    def __init__(self):
        config.ensure_dirs()
        self.settings = config.Settings()
        self.db = TagDB(config.TAGDB_PATH)
        self.client = PM3Client()
        self.battery = 100
        self.field = ""

    def refresh_battery(self) -> int:
        """Read the Cardputer's BQ27220 fuel gauge if present."""
        for p in ("/sys/class/power_supply/BAT0/capacity",
                  "/sys/class/power_supply/battery/capacity"):
            try:
                self.battery = int(Path(p).read_text().strip())
                break
            except (OSError, ValueError):
                continue
        return self.battery


class ProxApp(App):
    CSS_PATH = "styles/app.tcss"
    TITLE = "Proxmark 5"

    BINDINGS = [
        ("escape", "back", "Back"),
        ("q", "request_quit", "Quit"),
    ]

    def __init__(self, services: Services | None = None, **kw):
        super().__init__(**kw)
        self.services = services or Services()

    def on_mount(self) -> None:
        from .screens.home import HomeScreen
        self.services.refresh_battery()
        self.push_screen(HomeScreen())
        # Warm the link to the device in the background.
        self.connect_device()

    def connect_device(self) -> None:
        self.run_worker(self._connect, thread=True, exclusive=False)

    def _connect(self) -> None:
        self.services.client.connect()

    def action_back(self) -> None:
        if len(self.screen_stack) > 1:
            self.pop_screen()

    def action_request_quit(self) -> None:
        self.services.client.close()
        self.exit()


def main():
    app = ProxApp()
    app.run()


if __name__ == "__main__":
    main()
