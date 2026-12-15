"""Wiegand H10301 calculator — graphical, with on-screen entry."""
from __future__ import annotations

from ..gui import Screen
from ..widgets import LogView, action_hints
from .. import draw, theme as T
from ...pm3 import wiegand as W


class WiegandScreen(Screen):
    title = "Wiegand"
    text_mode = True

    def __init__(self, app):
        super().__init__(app)
        self.value = ""
        self.log = LogView((6, 64, T.W - 12, T.H - 64 - 15))
        self.log.write("Encode: type  FC CN   e.g. 101 12345", T.TEXT_DIM)
        self.log.write("Decode: type  0xHEX    e.g. 0x2004A1", T.TEXT_DIM)

    def on_char(self, ch):
        if len(self.value) < 24:
            self.value += ch

    def on_action(self, a):
        if a == "del":
            self.value = self.value[:-1]
        elif a == "ok":
            self._calc()

    def _calc(self):
        txt = self.value.strip()
        self.value = ""
        if not txt:
            return
        try:
            if txt.lower().startswith("0x") or all(c in "0123456789abcdefABCDEF" for c in txt):
                r = W.decode_h10301(txt)
                ok = "ok" if r["parity_ok"] else "BAD"
                col = T.GOOD if r["parity_ok"] else T.BAD
                self.log.write(f"Decode {txt}  ->  FC {r['fc']}  CN {r['cn']}  ({ok})", col)
                self.log.write(f"  clone: lf hid clone -w H10301 --fc {r['fc']} --cn {r['cn']}",
                               T.TEXT_DIM)
            else:
                fc, cn = txt.split()
                r = W.encode_h10301(int(fc), int(cn))
                self.log.write(f"Encode FC {r['fc']} CN {r['cn']}  ->  hex {r['hex']}", T.GOOD)
                self.log.write(f"  {r['binary']}", T.TEXT_DIM)
        except Exception as e:  # noqa: BLE001
            self.log.write(f"Error: {e}", T.BAD)

    def draw(self, surf):
        draw.text(surf, "Wiegand H10301 (26-bit)", (8, 18), 13, T.CAT["tool"], bold=True)
        box = (6, 40, T.W - 12, 18)
        draw.panel(surf, box, color=T.BG_BOT, radius=4, stroke=T.ACCENT)
        import time
        caret = "|" if int(time.time() * 2) % 2 else " "
        draw.text_clip(surf, (self.value or "") + caret, (12, 44), T.W - 24, 12, T.TEXT)
        self.log.draw(surf)
        action_hints(surf, [("type", "FC CN / 0xHEX"), ("Enter", "calc"), ("Esc", "back")])
