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
        from .. import __version__
        self.version = __version__
        config.log(f"STARTUP pm5app v{__version__}")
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
        self.web = None
        self.web_error = ""
        if self.settings["web_enabled"]:
            self.start_web()

    def start_web(self) -> bool:
        """Start the optional phone web UI; returns True if it's listening.

        The Cardputer's P4wnP1 image often already serves a web UI on 8080/80,
        so the requested port may be taken. Rather than silently failing (the
        toggle looked dead), we try the chosen port and a few fallbacks, record
        the one that worked, and keep a human-readable error if none did.
        """
        self.web_error = ""
        try:
            from ..web import WebServer
        except Exception as e:  # noqa: BLE001
            self.web_error = f"import failed: {e}"
            config.log(f"WEB import exc: {e}")
            return False
        want = int(self.settings["web_port"])
        for port in [want, 8080, 8088, 8090, 8800, 9090][:6]:
            try:
                self.web = WebServer(self, port)
                if self.web.start():
                    self.settings["web_port"] = port
                    self.settings["web_enabled"] = True
                    return True
            except Exception as e:  # noqa: BLE001
                self.web_error = str(e)
                config.log(f"WEB start exc :{port}: {e}")
        self.web = None
        self.web_error = self.web_error or f"port {want} busy (P4wnP1 web UI?)"
        config.log(f"WEB start failed: {self.web_error}")
        return False

    def stop_web(self) -> None:
        if self.web:
            self.web.stop()
            self.web = None
        self.web_error = ""
        self.settings["web_enabled"] = False

    def web_url(self) -> str:
        try:
            from ..web import lan_ip
            return f"http://{lan_ip()}:{self.settings['web_port']}"
        except Exception:  # noqa: BLE001
            return "—"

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
        self.busy_label = ""
        self._busy_t0 = 0.0
        self._results: "queue.Queue" = queue.Queue()
        self._running = True

    EXIT_HOLD = 3.0          # seconds to hold Esc to quit the app
    _EXIT_SHOW = 0.5         # show the countdown once held this long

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
    def run_async(self, work, done=None, label="Working"):
        """Run blocking work (a pm3 call) off the render thread."""
        self.busy = True
        self.busy_label = label
        self._busy_t0 = time.time()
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
                self.busy_label = ""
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
        held = self.input.esc_held_for()
        if held >= self.EXIT_HOLD:
            self.quit(); return
        for key in self.input.poll():
            self.dispatch(key)
        self._drain_results()
        self.top.update()
        draw.background(self.surf)
        self.draw_statusbar()
        self.top.draw(self.surf)
        if self.busy:
            self._draw_activity(self.surf)
        if held >= self._EXIT_SHOW:
            self._draw_exit_countdown(self.surf, held)
        self.display.blit(self.surf)

    def _draw_activity(self, s):
        """Thin animated activity bar + label just under the status bar."""
        y = 16
        pygame.draw.rect(s, T.BG_BOT, (0, y, T.W, 8))
        t = time.time() - self._busy_t0
        w = 70                                   # moving indeterminate chunk
        x = int((t * 160) % (T.W + w)) - w
        pygame.draw.rect(s, T.ACCENT, (max(0, x), y + 2, min(w, T.W - max(0, x)), 4),
                         border_radius=2)
        secs = int(t)
        label = f"{self.busy_label}… {secs}s" if secs else f"{self.busy_label}…"
        draw.text(s, label, (6, y - 1), 9, T.ACCENT)

    def _draw_exit_countdown(self, s, held):
        """Card shown while Esc is held: counts down to app exit."""
        remain = max(0.0, self.EXIT_HOLD - held)
        frac = min(1.0, held / self.EXIT_HOLD)
        w, h = 180, 56
        x, y = (T.W - w) // 2, (T.H - h) // 2
        draw.panel(s, (x, y, w, h), color=T.PANEL, radius=8,
                   stroke=T.BAD, stroke_w=2)
        draw.text(s, f"Exiting in {remain:0.1f}s", (x + w // 2, y + 8), 13,
                  T.TEXT, bold=True, align="center")
        draw.text(s, "release Esc to cancel", (x + w // 2, y + 24), 10,
                  T.TEXT_DIM, align="center")
        bx, bw = x + 12, w - 24
        pygame.draw.rect(s, T.BG_BOT, (bx, y + 40, bw, 6), border_radius=3)
        pygame.draw.rect(s, T.BAD, (bx, y + 40, int(bw * frac), 6), border_radius=3)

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
