"""A dashboard tile — a coloured, focusable button with a title + sublabel."""
from __future__ import annotations

from textual.widgets import Button


class Tile(Button):
    def __init__(self, key: str, title: str, sub: str, variant: str = "default"):
        # Two-line label; the sublabel is dimmed.
        label = f"{title}\n[dim]{sub}[/]"
        super().__init__(label, id=f"tile_{key}", classes=f"tile tile-{variant}")
        self.can_focus = True
        self.tile_key = key
