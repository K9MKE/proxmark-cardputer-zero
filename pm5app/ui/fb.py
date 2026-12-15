"""Display backends: write a pygame Surface to the Linux framebuffer.

We render everything to an off-screen Surface and push it to the panel. The
Cardputer's ST7789 is exposed as a standard Linux framebuffer (fbdev, or DRM
with fbdev emulation), so writing to /dev/fb0 works without X, DRM/GBM or mesa —
the lightest dependency footprint for an embedded handheld.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pygame


def _read_int(path, default=None):
    try:
        return int(Path(path).read_text().strip())
    except Exception:  # noqa: BLE001
        return default


class FramebufferDisplay:
    def __init__(self, dev="/dev/fb0"):
        self.dev = dev
        sysfs = "/sys/class/graphics/fb0"
        vs = ""
        try:
            vs = Path(f"{sysfs}/virtual_size").read_text().strip()
        except Exception:  # noqa: BLE001
            pass
        if "," in vs:
            self.xres, self.yres = (int(x) for x in vs.split(",")[:2])
        else:
            self.xres, self.yres = 320, 170
        self.bpp = _read_int(f"{sysfs}/bits_per_pixel", 16)
        self.stride = _read_int(f"{sysfs}/stride", self.xres * self.bpp // 8)
        self._fd = os.open(dev, os.O_RDWR)

    def blit(self, surf: pygame.Surface):
        if surf.get_size() != (self.xres, self.yres):
            surf = pygame.transform.smoothscale(surf, (self.xres, self.yres))
        arr = pygame.surfarray.array3d(surf).transpose(1, 0, 2)  # (H,W,3) RGB
        if self.bpp == 16:
            frame = self._to_rgb565(arr)
        else:
            frame = self._to_bgrx(arr)
        row_bytes = arr.shape[1] * (self.bpp // 8)
        if self.stride and self.stride != row_bytes:
            padded = np.zeros((self.yres, self.stride), dtype=np.uint8)
            padded[:, :row_bytes] = frame.reshape(self.yres, row_bytes)
            frame = padded
        os.pwrite(self._fd, frame.tobytes(), 0)

    @staticmethod
    def _to_rgb565(arr):
        r = (arr[:, :, 0].astype(np.uint16) >> 3) << 11
        g = (arr[:, :, 1].astype(np.uint16) >> 2) << 5
        b = (arr[:, :, 2].astype(np.uint16) >> 3)
        return (r | g | b).astype("<u2")

    @staticmethod
    def _to_bgrx(arr):
        h, w, _ = arr.shape
        out = np.zeros((h, w, 4), dtype=np.uint8)
        out[:, :, 0] = arr[:, :, 2]   # B
        out[:, :, 1] = arr[:, :, 1]   # G
        out[:, :, 2] = arr[:, :, 0]   # R
        out[:, :, 3] = 255
        return out

    def close(self):
        try:
            os.close(self._fd)
        except Exception:  # noqa: BLE001
            pass


class OffscreenDisplay:
    """No real panel: optionally dump frames to PNG (dev / screenshots)."""

    def __init__(self, dump_dir=None):
        self.dump_dir = dump_dir
        self.n = 0

    def blit(self, surf: pygame.Surface):
        if self.dump_dir:
            os.makedirs(self.dump_dir, exist_ok=True)
            pygame.image.save(surf, os.path.join(self.dump_dir, f"frame_{self.n:03d}.png"))
            self.n += 1

    def close(self):
        pass


def make_display():
    """Pick a real framebuffer if present and allowed, else offscreen."""
    if os.environ.get("PM5APP_FB") == "0":
        return OffscreenDisplay(os.environ.get("PM5APP_DUMP"))
    if os.path.exists("/dev/fb0"):
        try:
            return FramebufferDisplay()
        except Exception:  # noqa: BLE001
            pass
    return OffscreenDisplay(os.environ.get("PM5APP_DUMP"))
