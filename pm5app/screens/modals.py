"""Small reusable modal dialogs sized for the tiny screen."""
from __future__ import annotations

from typing import Callable, Optional

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, ListItem, ListView


class NameInput(ModalScreen[Optional[str]]):
    """Ask for a short name; returns the string or None if cancelled."""

    BINDINGS = [("escape", "dismiss(None)", "Cancel")]

    def __init__(self, prompt: str, default: str = ""):
        super().__init__()
        self._prompt, self._default = prompt, default

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal"):
            yield Label(self._prompt)
            yield Input(value=self._default, id="nameinput")

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, e: Input.Submitted):
        self.dismiss(e.value.strip() or None)


class Confirm(ModalScreen[bool]):
    """Yes/No confirmation for a destructive or irreversible step."""

    BINDINGS = [("escape", "dismiss(False)", "No"), ("y", "yes", "Yes"), ("n", "dismiss(False)", "No")]

    def __init__(self, message: str):
        super().__init__()
        self._message = message

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal"):
            yield Label(self._message, id="confirm_msg")
            yield Button("Yes (y)", variant="error", id="yes")
            yield Button("No (n)", id="no")

    def action_yes(self):
        self.dismiss(True)

    def on_button_pressed(self, e: Button.Pressed):
        self.dismiss(e.button.id == "yes")


class Picker(ModalScreen[Optional[str]]):
    """Pick one item from a list; returns the chosen id or None."""

    BINDINGS = [("escape", "dismiss(None)", "Cancel")]

    def __init__(self, title: str, items: list[tuple[str, str]]):
        super().__init__()
        self._title, self._items = title, items

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal"):
            yield Label(self._title)
            lv = ListView(
                *[ListItem(Label(lbl), id=f"p_{iid}") for iid, lbl in self._items]
            )
            yield lv

    def on_mount(self):
        self.query_one(ListView).focus()

    def on_list_view_selected(self, e: ListView.Selected):
        self.dismiss(e.item.id.removeprefix("p_"))
