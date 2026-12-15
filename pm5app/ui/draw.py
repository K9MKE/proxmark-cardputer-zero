"""Drawing primitives on a pygame Surface, tuned for the small screen."""
from __future__ import annotations

import pygame

from . import theme as T


def background(surf: pygame.Surface):
    """Vertical gradient backdrop."""
    top, bot = T.BG_TOP, T.BG_BOT
    h = surf.get_height()
    for y in range(h):
        t = y / h
        surf.fill(
            (int(top[0] + (bot[0] - top[0]) * t),
             int(top[1] + (bot[1] - top[1]) * t),
             int(top[2] + (bot[2] - top[2]) * t)),
            (0, y, surf.get_width(), 1))


def panel(surf, rect, color=None, radius=6, stroke=None, stroke_w=1):
    color = color or T.PANEL
    pygame.draw.rect(surf, color, rect, border_radius=radius)
    if stroke:
        pygame.draw.rect(surf, stroke, rect, width=stroke_w, border_radius=radius)


def text(surf, s, pos, size=13, color=None, bold=False, align="left"):
    color = color or T.TEXT
    img = T.font(size, bold).render(str(s), True, color)
    r = img.get_rect()
    if align == "left":
        r.topleft = pos
    elif align == "center":
        r.center = pos
    elif align == "right":
        r.topright = pos
    surf.blit(img, r)
    return r


def text_clip(surf, s, pos, maxw, size=13, color=None, bold=False):
    """Render text, truncating with an ellipsis to fit maxw."""
    f = T.font(size, bold)
    s = str(s)
    if f.size(s)[0] <= maxw:
        return text(surf, s, pos, size, color, bold)
    while s and f.size(s + "…")[0] > maxw:
        s = s[:-1]
    return text(surf, s + "…", pos, size, color, bold)


def pill(surf, s, pos, size=11, fg=None, bg=None, pad=4):
    fg = fg or T.TEXT
    bg = bg or T.PANEL_HI
    f = T.font(size)
    w, h = f.size(str(s))
    rect = pygame.Rect(pos[0], pos[1], w + pad * 2, h + 2)
    pygame.draw.rect(surf, bg, rect, border_radius=h)
    surf.blit(f.render(str(s), True, fg), (pos[0] + pad, pos[1] + 1))
    return rect


def meter(surf, label, value, rect, max_v=5):
    """A labelled difficulty bar. value 0 => N/A."""
    from .theme import DIFF, DIFFICULTY_TEXT
    x, y, w, h = rect
    text(surf, label, (x, y), 12, T.TEXT_DIM)
    bar_x = x + 46
    bar_w = w - 46 - 60
    pygame.draw.rect(surf, T.PANEL_HI, (bar_x, y + 1, bar_w, h - 3), border_radius=3)
    if value > 0:
        col = DIFF.get(value, T.WARN)
        fw = max(4, int(bar_w * value / max_v))
        pygame.draw.rect(surf, col, (bar_x, y + 1, fw, h - 3), border_radius=3)
        text(surf, DIFFICULTY_TEXT.get(value, "?"), (x + w, y), 12, col, True, align="right")
    else:
        text(surf, "n/a", (x + w, y), 12, T.TEXT_DIM, align="right")


def hline(surf, y, x0=0, x1=None, color=None):
    pygame.draw.line(surf, color or T.STROKE, (x0, y), (x1 or surf.get_width(), y))


def dot(surf, center, r, color):
    pygame.draw.circle(surf, color, center, r)
