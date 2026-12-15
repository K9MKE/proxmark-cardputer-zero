"""The graphical application: render loop, screen stack, async worker."""
from __future__ import annotations

import os
import queue
import threading
import time
from pathlib import Path

import pygame

from .. import config
from ..db.tagdb import TagDB
from ..pm3.client import PM3Client
from . import draw, fb, theme as T
from .input import InputHub, SyntheticInput, to_action, HOME, BACK


class Services:
    def __init__(self):
        config.ensure_dirs()
        self.settings = config.Settings()
        self.db = TagDB(config.TAGDB_PATH)
        self.client = PM3Client()
        # Restore the last successful connection (don't dial yet — the
        # Connection screen / first command will open the link in a worker).
        saved = self.settings["last_conn"]
        if saved and not self.client.mock:
            from ..pm3.transport import ConnSpec
            spec = ConnSpec.from_dict(saved)
            if spec:
                self.client.spec = spec
        self.battery = 100
        self.field = ""

    def refresh_battery(self):
        for p in ("/sys/class/power_supply/BAT0/capacity",
                  "/sys/class/power_supply/battery/capacity"):
            try:
                self.battery = int(Path(p).read_text().strip()); break
            except Exception:  # noqa: BLE001
                continue
        return self.battery


class Screen:
    title = ""
    text_mode = False

    def __init__(self, app: "App"):
        self.app = app
        self.services = app.services

    def on_show(self): ...
    def on_action(self, action: str): ...
    def on_char(self, ch: str): ...
    def update(self): ...
    def draw(self, surf: pygame.Surface): ...


class App:
    FPS = 18

    def __init__(self, offscreen=False):
        self.services = Services()
        self.display = fb.OffscreenDisplay(os.environ.get("PM5APP_DUMP")) \
            if offscreen else fb.make_display()
        self.input = SyntheticInput() if offscreen else InputHub()
        if not getattr(self.input, "ok", False):
            # No evdev keyboard reachable (e.g. permissions) -> synthetic (keeps
            # the UI alive; useful off-device).
            self.input = SyntheticInput()
        self.surf = pygame.Surface((T.W, T.H))
        self.stack: list[Screen] = []
        self.busy = False
        self._results: "queue.Queue" = queue.Queue()
        self._running = True

    # -- screen stack ------------------------------------------------------
    def push(self, screen: Screen):
        self.stack.append(screen)
        screen.on_show()

    def pop(self):
        if len(self.stack) > 1:
            self.stack.pop()

    def go_home(self):
        del self.stack[1:]

    @property
    def top(self) -> Screen:
        return self.stack[-1]

    # -- async worker ------------------------------------------------------
    def run_async(self, work, done=None):
        """Run blocking work (a pm3 call) off the render thread."""
        self.busy = True
        def _runner():
            try:
                res = work()
            except Exception as e:  # noqa: BLE001
                res = e
            self._results.put((res, done))
        threading.Thread(target=_runner, daemon=True).start()

    def _drain_results(self):
        try:
            while True:
                res, done = self._results.get_nowait()
                self.busy = False
                if done:
                    done(res)
        except queue.Empty:
            pass

    # -- loop --------------------------------------------------------------
    def dispatch(self, key):
        scr = self.top
        action = to_action(key, scr.text_mode)
        if action == BACK:
            if len(self.stack) > 1:
                self.pop()
            return
        if action == HOME:
            self.go_home(); return
        if action:
            scr.on_action(action)
        elif scr.text_mode and key.char:
            scr.on_char(key.char)
        elif key.char and key.char.isdigit():
            scr.on_action("num:" + key.char)   # quick-select for menus

    def tick(self):
        for key in self.input.poll():
            self.dispatch(key)
        self._drain_results()
        self.top.update()
        draw.background(self.surf)
        self.draw_statusbar()
        self.top.draw(self.surf)
        self.display.blit(self.surf)

    def draw_statusbar(self):
        s = self.surf
        pygame.draw.rect(s, T.PANEL, (0, 0, T.W, 15))
        draw.hline(s, 15, color=T.STROKE)
        draw.text(s, "PM5", (6, 2), 12, T.ACCENT, bold=True)
        c = self.services.client
        name = "DEMO" if c.mock else c.backend_name
        col = T.WARN if c.mock else T.GOOD
        draw.dot(s, (34, 8), 3, col)
        draw.text(s, name, (41, 2), 11, T.TEXT_DIM)
        # field indicators
        lf_on = "LF" in self.services.field
        hf_on = "HF" in self.services.field
        draw.text(s, "LF", (T.W - 86, 2), 11, T.GOOD if lf_on else (70, 80, 95), bold=lf_on)
        draw.text(s, "HF", (T.W - 68, 2), 11, T.GOOD if hf_on else (70, 80, 95), bold=hf_on)
        # battery
        draw.text(s, f"{self.services.battery}%", (T.W - 6, 2), 11, T.TEXT_DIM, align="right")
        if self.busy:
            t = int(time.time() * 6) % 4
            draw.text(s, "." * (t + 1), (T.W - 44, 2), 12, T.ACCENT)

    def run(self):
        from .screens.home import HomeScreen
        self.services.refresh_battery()
        self.push(HomeScreen(self))
        self.run_async(lambda: self.services.client.connect())
        clock = pygame.time.Clock()
        while self._running:
            self.tick()
            clock.tick(self.FPS)
        self.input.stop()
        self.display.close()

    def quit(self):
        self._running = False


def main():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")  # we blit manually
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    pygame.display.init()
    pygame.font.init()
    App().run()


if __name__ == "__main__":
    main()
