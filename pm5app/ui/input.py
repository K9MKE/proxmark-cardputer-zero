"""Cardputer Zero keyboard handling.

The Cardputer Zero has 46 keys and **no dedicated arrow keys**. The community
convention (and the official app guide) is a letter d-pad:

    F = Up   X = Down   Z = Left   C = Right
    Enter = OK/Select   Esc = Back  (hold Esc = Home, handled by the OS)
    Fn + F/X/Z/C = arrows while a text field is focused

So navigation uses bare F/X/Z/C outside text fields; inside a text field those
letters type normally and Fn turns them into cursor moves. Real arrow keys and
number keys are honoured too, for USB keyboards and convenience.

Input is read from the keyboard's evdev device in a background thread and
normalised into Key events. `to_action()` maps a Key to a high-level UI action
given whether a text field is focused.
"""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from typing import Optional

# Actions the UI understands.
UP, DOWN, LEFT, RIGHT = "up", "down", "left", "right"
OK, BACK, HOME, TAB, DEL = "ok", "back", "home", "tab", "del"


@dataclass
class Key:
    code: int                  # evdev KEY_* code
    char: str = ""             # printable character if any
    fn: bool = False
    shift: bool = False


# Letter d-pad (evdev key names).
_DPAD = {"KEY_F": UP, "KEY_X": DOWN, "KEY_Z": LEFT, "KEY_C": RIGHT}
# Real arrows / editing keys.
_DIRECT = {
    "KEY_UP": UP, "KEY_DOWN": DOWN, "KEY_LEFT": LEFT, "KEY_RIGHT": RIGHT,
    "KEY_ENTER": OK, "KEY_KPENTER": OK, "KEY_ESC": BACK, "KEY_TAB": TAB,
}
_DIGITS = {f"KEY_{i}": str(i) for i in range(10)}


def to_action(key: Key, text_mode: bool) -> Optional[str]:
    """Map a Key to a nav action, or None if it's text/handled elsewhere."""
    import evdev
    name = evdev.ecodes.KEY.get(key.code)
    if isinstance(name, list):
        name = name[0]
    if name in _DIRECT:
        return _DIRECT[name]
    if name == "KEY_BACKSPACE":
        return DEL if text_mode else BACK
    if name == "KEY_SPACE" and not text_mode:
        return OK
    # Letter d-pad: active as arrows outside text fields, or with Fn inside.
    if name in _DPAD and (not text_mode or key.fn):
        return _DPAD[name]
    return None


class InputHub:
    """Reads the keyboard device(s) in a thread; yields Key events via a queue."""

    def __init__(self):
        self.q: "queue.Queue[Key]" = queue.Queue()
        self._stop = threading.Event()
        self._devices = []
        self._fn = False
        self._shift = False
        self._esc_at = 0.0          # monotonic time Esc went down, 0 if up
        self.ok = self._open_devices()
        if self.ok:
            threading.Thread(target=self._loop, daemon=True).start()

    def _open_devices(self) -> bool:
        try:
            import evdev
        except Exception:  # noqa: BLE001
            return False
        found = []
        for path in evdev.list_devices():
            try:
                d = evdev.InputDevice(path)
                caps = d.capabilities()
                if evdev.ecodes.EV_KEY in caps and len(caps[evdev.ecodes.EV_KEY]) > 20:
                    found.append(d)
            except Exception:  # noqa: BLE001
                continue
        self._devices = found
        return bool(found)

    def _loop(self):
        import evdev
        from select import select
        fds = {d.fd: d for d in self._devices}
        E = evdev.ecodes
        while not self._stop.is_set():
            r, _, _ = select(fds, [], [], 0.2)
            for fd in r:
                for ev in fds[fd].read():
                    if ev.type != E.EV_KEY:
                        continue
                    name = E.KEY.get(ev.code)
                    if isinstance(name, list):
                        name = name[0]
                    down = ev.value in (1, 2)   # press or autorepeat
                    if name in ("KEY_FN",):
                        self._fn = down; continue
                    if name in ("KEY_LEFTSHIFT", "KEY_RIGHTSHIFT"):
                        self._shift = down; continue
                    # Esc: track hold for the exit countdown; emit BACK once on
                    # the initial press only (no autorepeat spam of BACK).
                    if name == "KEY_ESC":
                        if ev.value == 1:
                            self._esc_at = time.monotonic()
                            self.q.put(Key(ev.code))
                        elif ev.value == 0:
                            self._esc_at = 0.0
                        continue
                    if ev.value == 1 or ev.value == 2:
                        self.q.put(Key(ev.code, _char(name, self._shift),
                                       self._fn, self._shift))

    def poll(self):
        out = []
        try:
            while True:
                out.append(self.q.get_nowait())
        except queue.Empty:
            pass
        return out

    def esc_held_for(self) -> float:
        """Seconds the Esc key has been held, or 0.0 if it's up."""
        return (time.monotonic() - self._esc_at) if self._esc_at else 0.0

    def stop(self):
        self._stop.set()


def _char(name: Optional[str], shift: bool) -> str:
    if not name or not name.startswith("KEY_"):
        return ""
    body = name[4:]
    if len(body) == 1 and body.isalpha():
        return body if shift else body.lower()
    if body in ("1","2","3","4","5","6","7","8","9","0"):
        return body
    special = {"SPACE": " ", "DOT": ".", "COMMA": ",", "MINUS": "-",
               "SLASH": "/", "SEMICOLON": ";", "APOSTROPHE": "'",
               "EQUAL": "=", "COLON": ":"}
    return special.get(body, "")


class SyntheticInput:
    """Dev/offscreen input source: the harness pushes Key events."""

    def __init__(self):
        self._q = []
        self.ok = True

    def push(self, key: Key):
        self._q.append(key)

    def poll(self):
        out, self._q = self._q, []
        return out

    def esc_held_for(self) -> float:
        return 0.0

    def stop(self):
        pass
