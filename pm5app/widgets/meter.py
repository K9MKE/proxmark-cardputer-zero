"""A small coloured difficulty meter (1–5) for the classification screen."""
from __future__ import annotations

from textual.widgets import Static


# green (easy) -> red (infeasible); index by difficulty 1..5
_COLORS = {1: "green", 2: "green", 3: "yellow", 4: "dark_orange", 5: "red"}


def meter_markup(label: str, value: int, max_v: int = 5, width: int = 10) -> str:
    """Return Rich markup for one labelled bar. value 0 => N/A."""
    if value <= 0:
        return f"{label:<7} [dim]— n/a —[/]"
    filled = max(1, round(value / max_v * width))
    color = _COLORS.get(value, "yellow")
    bar = f"[{color}]{'█' * filled}[/][dim]{'░' * (width - filled)}[/]"
    from ..pm3.classify import DIFFICULTY_LABELS
    return f"{label:<7} {bar} [b]{DIFFICULTY_LABELS.get(value, '?')}[/]"


class Meter(Static):
    def __init__(self, label: str, value: int, **kw):
        self._label, self._value = label, value
        super().__init__(meter_markup(label, value), **kw)

    def set_value(self, value: int):
        self._value = value
        self.update(meter_markup(self._label, value))
