"""Reusable graphical widgets for the screens."""
from __future__ import annotations

import pygame

from . import draw, theme as T


class ListMenu:
    """A vertical selectable list. Items: list of (label, sublabel, accent)."""

    def __init__(self, rect, row_h=16):
        self.rect = pygame.Rect(rect)
        self.row_h = row_h
        self.items: list[tuple] = []
        self.index = 0
        self.scroll = 0

    def set_items(self, items):
        self.items = items
        self.index = min(self.index, max(0, len(items) - 1))

    @property
    def visible_rows(self):
        return max(1, self.rect.height // self.row_h)

    def move(self, d):
        if not self.items:
            return
        self.index = (self.index + d) % len(self.items)
        if self.index < self.scroll:
            self.scroll = self.index
        elif self.index >= self.scroll + self.visible_rows:
            self.scroll = self.index - self.visible_rows + 1

    def selected(self):
        return self.index if self.items else -1

    def draw(self, surf):
        x, y, w = self.rect.x, self.rect.y, self.rect.width
        for i in range(self.scroll, min(len(self.items), self.scroll + self.visible_rows)):
            label, sub, accent = (self.items[i] + (None,))[:3]
            ry = y + (i - self.scroll) * self.row_h
            sel = (i == self.index)
            if sel:
                draw.panel(surf, (x, ry, w, self.row_h - 1),
                           color=T.PANEL_HI, radius=4, stroke=accent or T.ACCENT)
            bar = accent or T.ACCENT
            pygame.draw.rect(surf, bar, (x + 2, ry + 3, 3, self.row_h - 7),
                             border_radius=2)
            draw.text_clip(surf, label, (x + 10, ry + 2),
                           w - (70 if sub else 16), 12,
                           T.TEXT if sel else T.TEXT, bold=sel)
            if sub:
                draw.text(surf, sub, (x + w - 6, ry + 3), 10, T.TEXT_DIM, align="right")


class TileGrid:
    """Home dashboard: a grid of coloured tiles. tiles: (key,title,sub,cat)."""

    def __init__(self, rect, cols=3, rows=2, gap=5):
        self.rect = pygame.Rect(rect)
        self.cols, self.rows, self.gap = cols, rows, gap
        self.tiles: list[tuple] = []
        self.index = 0
        self.page = 0

    def set_tiles(self, tiles):
        self.tiles = tiles

    @property
    def per_page(self):
        return self.cols * self.rows

    def move(self, dx, dy):
        """Move across the whole tile list; the page follows the selection.

        Left/Right step one tile (crossing rows/pages); Up/Down step a full
        row. Clamped to the real tiles so there are no dead cells or stuck edges.
        """
        if not self.tiles:
            return
        n = len(self.tiles)
        idx = self.index + dx + dy * self.cols
        idx = max(0, min(n - 1, idx))
        self.index = idx
        self.page = idx // self.per_page

    def selected_key(self):
        return self.tiles[self.index][0] if self.tiles else None

    def draw(self, surf):
        x, y = self.rect.x, self.rect.y
        tw = (self.rect.width - self.gap * (self.cols - 1)) // self.cols
        th = (self.rect.height - self.gap * (self.rows - 1)) // self.rows
        start = self.page * self.per_page
        for n in range(start, min(len(self.tiles), start + self.per_page)):
            key, title, sub, cat = self.tiles[n]
            local = n - start
            r, c = divmod(local, self.cols)
            tx = x + c * (tw + self.gap)
            ty = y + r * (th + self.gap)
            accent = T.CAT.get(cat, T.ACCENT)
            sel = (n == self.index)
            draw.panel(surf, (tx, ty, tw, th),
                       color=T.PANEL_HI if sel else T.PANEL, radius=6,
                       stroke=accent if sel else T.STROKE,
                       stroke_w=2 if sel else 1)
            pygame.draw.rect(surf, accent, (tx, ty, tw, 3),
                             border_top_left_radius=6, border_top_right_radius=6)
            draw.text_clip(surf, title, (tx + 6, ty + 9), tw - 10, 13,
                           T.TEXT, bold=True)
            draw.text_clip(surf, sub, (tx + 6, ty + th - 15), tw - 10, 10, T.TEXT_DIM)


class LogView:
    """Scrolling, colour-tagged text log. Append (text, color) tuples."""

    def __init__(self, rect, size=11):
        self.rect = pygame.Rect(rect)
        self.size = size
        self.lines: list[tuple] = []

    def write(self, text, color=None):
        self.lines.append((str(text), color or T.TEXT))
        maxv = self.rect.height // (self.size + 1)
        if len(self.lines) > maxv * 3:
            self.lines = self.lines[-maxv * 3:]

    def clear(self):
        self.lines = []

    def draw(self, surf):
        draw.panel(surf, self.rect, color=T.BG_BOT, radius=5, stroke=T.STROKE)
        rows = self.rect.height // (self.size + 1)
        shown = self.lines[-rows:]
        y = self.rect.y + 3
        for text, color in shown:
            draw.text_clip(surf, text, (self.rect.x + 5, y),
                           self.rect.width - 10, self.size, color)
            y += self.size + 1


class ActionBar:
    """A horizontal row of selectable actions (Left/Right + Enter)."""

    def __init__(self, rect, actions):
        self.rect = pygame.Rect(rect)
        self.actions = list(actions)   # list of (key, label)
        self.index = 0

    def move(self, d):
        self.index = (self.index + d) % len(self.actions)

    def current(self):
        return self.actions[self.index][0]

    def draw(self, surf):
        n = len(self.actions)
        gap = 4
        bw = (self.rect.width - gap * (n - 1)) // n
        for i, (key, label) in enumerate(self.actions):
            bx = self.rect.x + i * (bw + gap)
            sel = (i == self.index)
            draw.panel(surf, (bx, self.rect.y, bw, self.rect.height),
                       color=T.ACCENT_DK if sel else T.PANEL, radius=5,
                       stroke=T.ACCENT if sel else T.STROKE, stroke_w=2 if sel else 1)
            draw.text(surf, label, (bx + bw // 2, self.rect.y + 3), 11,
                      T.TEXT if sel else T.TEXT_DIM, bold=sel, align="center")


def action_hints(surf, hints):
    """Bottom hint bar: list of (key, label)."""
    y = T.H - 13
    pygame.draw.rect(surf, T.PANEL, (0, y, T.W, 13))
    draw.hline(surf, y, color=T.STROKE)
    x = 5
    for key, label in hints:
        r = draw.pill(surf, key, (x, y + 1), 10, T.BG_TOP, T.ACCENT)
        x = r.right + 3
        r2 = draw.text(surf, label, (x, y + 2), 10, T.TEXT_DIM)
        x = r2.right + 8
