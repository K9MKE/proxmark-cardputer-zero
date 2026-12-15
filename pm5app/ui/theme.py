"""Visual theme for the 320x170 Cardputer Zero screen.

Colours, fonts and metrics in one place so the whole GUI reads as one system.
A dark, Proxmark-flavoured palette with a cyan accent.
"""
from __future__ import annotations

import pygame

# Native panel resolution (landscape).
W, H = 320, 170

# --- palette (RGB) ----------------------------------------------------------
BG_TOP     = (14, 18, 26)
BG_BOT     = (8, 10, 16)
PANEL      = (24, 30, 42)
PANEL_HI   = (33, 42, 58)
STROKE     = (48, 60, 80)
TEXT       = (226, 234, 245)
TEXT_DIM   = (138, 152, 172)
ACCENT     = (54, 200, 255)      # cyan
ACCENT_DK  = (18, 90, 120)
GOOD       = (64, 210, 140)
WARN       = (245, 190, 72)
BAD        = (240, 96, 104)
GOLD       = (255, 196, 0)

# Category colours for home tiles / headers.
CAT = {
    "rf":     (54, 160, 255),
    "attack": (240, 96, 104),
    "db":     (64, 210, 140),
    "tool":   (170, 140, 255),
    "sys":    (120, 140, 165),
}

# Difficulty meter colours (1 easy .. 5 infeasible).
DIFF = {1: GOOD, 2: GOOD, 3: WARN, 4: (255, 150, 60), 5: BAD}
DIFFICULTY_TEXT = {1: "Trivial", 2: "Easy", 3: "Moderate", 4: "Hard", 5: "No"}

_FONT_CACHE: dict = {}
_FONT_PATH = None


def _font_path():
    global _FONT_PATH
    if _FONT_PATH is None:
        # Prefer a clean bundled/ system sans; fall back to pygame default.
        for name in ("dejavusans", "notosans", "liberationsans", "freesans"):
            p = pygame.font.match_font(name)
            if p:
                _FONT_PATH = p
                break
        else:
            _FONT_PATH = ""   # pygame default
    return _FONT_PATH


def font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    f = _FONT_CACHE.get(key)
    if f is None:
        path = _font_path()
        if path:
            f = pygame.font.Font(path, size)
            f.set_bold(bold)
        else:
            f = pygame.font.SysFont(None, size + 2, bold=bold)
        _FONT_CACHE[key] = f
    return f
