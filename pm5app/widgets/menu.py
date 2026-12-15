"""A compact, keyboard-first menu list with number-key shortcuts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from textual.binding import Binding
from textual.message import Message
from textual.widgets import ListItem, ListView, Label


@dataclass
class MenuItem:
    key: str              # id string
    label: str
    icon: str = "•"
    hint: str = ""


class Menu(ListView):
    """ListView where 1-9 jump to an item and Enter activates it."""

    BINDINGS = [Binding(str(n), f"jump({n})", show=False) for n in range(1, 10)]

    class Activated(Message):
        def __init__(self, item_key: str) -> None:
            self.item_key = item_key
            super().__init__()

    def __init__(self, items: list[MenuItem], **kw):
        self._items = items
        super().__init__(**kw)

    def compose(self):
        for i, it in enumerate(self._items, 1):
            num = f"[dim]{i}[/]" if i <= 9 else " "
            hint = f"  [dim]{it.hint}[/]" if it.hint else ""
            yield ListItem(Label(f"{num} {it.icon} {it.label}{hint}"), id=f"mi_{it.key}")

    def action_jump(self, n: int) -> None:
        if 1 <= n <= len(self._items):
            self.index = n - 1
            self.post_message(self.Activated(self._items[n - 1].key))

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        key = event.item.id.removeprefix("mi_")
        self.post_message(self.Activated(key))
