"""Card classification + clone/crack difficulty assessment."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, RichLog, Static

from .base import BaseScreen
from .modals import Picker
from ..pm3 import commands as C
from ..pm3.classify import assess, DIFFICULTY_LABELS
from ..pm3.parsers import parse_lf_search, parse_hf_search
from ..widgets.meter import meter_markup


class ClassifyScreen(BaseScreen):
    """Scan a card (or pick a saved one) and show how hard it is to clone/crack."""

    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="classify"):
            yield Static("[b cyan]Card Security Assessment[/]", id="ctitle")
            yield Static("Scan a card or pick a saved one.", id="cheadline")
            yield Static(meter_markup("Clone", 0), id="m_clone")
            yield Static(meter_markup("Crack", 0), id="m_crack")
            yield RichLog(id="cdetail", wrap=True, markup=True, max_lines=8)
            with Horizontal(id="actions"):
                yield Button("Scan LF [l]", id="lf", variant="primary")
                yield Button("Scan HF [h]", id="hf", variant="primary")
                yield Button("Saved [s]", id="saved")

    BINDINGS = [("l", "scan_lf", "Scan LF"), ("h", "scan_hf", "Scan HF"),
                ("s", "saved", "Saved")]

    def _detail(self, t): self.query_one("#cdetail", RichLog).write(t)

    # -- scanning ----------------------------------------------------------
    def action_scan_lf(self):
        self._scan(C.LF_SEARCH, "LF")

    def action_scan_hf(self):
        self._scan(C.HF_SEARCH, "HF")

    def _scan(self, cmd, band):
        self.set_busy(True)
        self.query_one("#cheadline", Static).update(f"[yellow]Scanning {band}…[/]")
        self.run_worker(lambda: self._do(cmd, band), thread=True)

    def _do(self, cmd, band):
        res = self.services.client.run(cmd)
        parsed = (parse_lf_search if band == "LF" else parse_hf_search)(res.raw)
        self.app.call_from_thread(self._show, parsed)

    def _show(self, parsed, has_dump=False):
        self.set_busy(False)
        tech = parsed.get("tech")
        if not tech:
            self.query_one("#cheadline", Static).update("[red]No known tag found.[/]")
            return
        a = assess(tech, {k: v for k, v in parsed.items() if k not in ("tech", "uid")},
                   has_dump=has_dump)
        p = a.profile
        self.query_one("#ctitle", Static).update(
            f"[b cyan]{p.name}[/]  [dim]{p.band} · {p.crypto}[/]")
        self.query_one("#cheadline", Static).update(f"[b]{a.headline}[/]")
        self.query_one("#m_clone", Static).update(meter_markup("Clone", a.clone))
        self.query_one("#m_crack", Static).update(meter_markup("Crack", a.crack))
        log = self.query_one("#cdetail", RichLog)
        log.clear()
        if parsed.get("uid"):
            log.write(f"[dim]UID[/] {parsed['uid']}")
        log.write(f"[dim]Carrier:[/] {p.carrier}")
        log.write(f"[dim]Attacks:[/] {', '.join(p.attacks)}")
        for r in a.reasons:
            log.write(f"[yellow]•[/] {r}")
        log.write(f"[dim]{p.note}[/]")

    # -- saved cards -------------------------------------------------------
    def action_saved(self):
        tags = self.services.db.tags
        if not tags:
            self.query_one("#cheadline", Static).update("[red]No saved cards.[/]")
            return
        items = [(t.id, f"{t.name}  [{t.tech_label}]") for t in tags]
        def _picked(tid):
            if not tid:
                return
            t = self.services.db.get(tid)
            parsed = dict(t.data); parsed["tech"] = t.tech; parsed["uid"] = t.uid
            self._show(parsed, has_dump=bool(t.dump_path))
        self.app.push_screen(Picker("Assess which card?", items), _picked)

    def on_button_pressed(self, e: Button.Pressed):
        {"lf": self.action_scan_lf, "hf": self.action_scan_hf,
         "saved": self.action_saved}[e.button.id]()
