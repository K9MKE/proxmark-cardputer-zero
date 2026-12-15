"""Wiegand (H10301 26-bit) calculator — encode & decode access-control cards."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.widgets import Input, RichLog, Static

from .base import BaseScreen
from ..pm3 import wiegand as W


class WiegandScreen(BaseScreen):
    def compose(self) -> ComposeResult:
        yield self.make_status()
        with Vertical(id="wieg"):
            yield Static("[b cyan]Wiegand H10301 (26-bit)[/]")
            yield Static("[dim]Encode: FC CN   |   Decode: 0xHEX[/]")
            yield Input(placeholder="e.g. 101 12345   or   0x2004A1", id="win")
            yield RichLog(id="wlog", wrap=True, markup=True)

    def on_mount(self):
        super().on_mount()
        self.query_one(Input).focus()

    def on_input_submitted(self, e: Input.Submitted):
        log = self.query_one("#wlog", RichLog)
        txt = e.value.strip()
        self.query_one(Input).value = ""
        try:
            if txt.lower().startswith("0x") or (len(txt.split()) == 1 and
                                                all(c in "0123456789abcdefABCDEF" for c in txt)):
                r = W.decode_h10301(txt)
                ok = "[green]ok[/]" if r["parity_ok"] else "[red]BAD[/]"
                log.write(f"[b]Decode[/] {txt} → FC [b]{r['fc']}[/]  CN [b]{r['cn']}[/]  "
                          f"parity {ok}")
                log.write(f"[dim]clone: lf hid clone -w H10301 --fc {r['fc']} --cn {r['cn']}[/]")
            else:
                fc, cn = txt.split()
                r = W.encode_h10301(int(fc), int(cn))
                log.write(f"[b]Encode[/] FC {r['fc']} CN {r['cn']} → "
                          f"hex [b]{r['hex']}[/]  ({r['bits']}-bit)")
                log.write(f"[dim]{r['binary']}[/]")
        except Exception as ex:  # noqa: BLE001
            log.write(f"[red]Error: {ex}[/]")
