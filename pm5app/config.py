"""App configuration and paths."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

APP_NAME = "pm5app"

# On the Cardputer Zero these land under the user's home on the SD card.
DATA_DIR = Path(os.environ.get("PM5APP_DATA",
                               Path.home() / ".local" / "share" / APP_NAME))
DUMP_DIR = DATA_DIR / "dumps"
TAGDB_PATH = DATA_DIR / "tags.json"
SETTINGS_PATH = DATA_DIR / "settings.json"
LOG_PATH = DATA_DIR / "pm5app.log"


def log(msg: str) -> None:
    """Append a timestamped line to the app's debug log (best-effort).

    Path: ~/.local/share/pm5app/pm5app.log — ask the user to `cat` it.
    """
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_PATH, "a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:  # noqa: BLE001
        pass

DEFAULTS = {
    "theme": "proxmark",
    "confirm_clone": True,     # ask before writing to a card
    "confirm_wipe": True,
    "sound": False,
    "lf_default_carrier": "T5577",
    "device_model": "pm5_bwm",  # which Proxmark the user has (transport.DEVICE_MODELS)
    "last_conn": None,          # last successful ConnSpec, as a dict
    "bt_mac": "",               # remembered BlueShark/BWM MAC
    "tcp_host": "192.168.4.1:18888",
    # Optional phone web UI: when on, the Cardputer hosts a mobile web app
    # (Chameleon-GO-style) so a phone browser gets the same feature set.
    "web_enabled": False,
    "web_port": 8080,
}


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DUMP_DIR.mkdir(parents=True, exist_ok=True)


class Settings:
    def __init__(self):
        self.values = dict(DEFAULTS)
        self.load()

    def load(self):
        if SETTINGS_PATH.exists():
            try:
                self.values.update(json.loads(SETTINGS_PATH.read_text()))
            except (json.JSONDecodeError, OSError):
                pass

    def save(self):
        ensure_dirs()
        SETTINGS_PATH.write_text(json.dumps(self.values, indent=2))

    def __getitem__(self, k):
        return self.values.get(k, DEFAULTS.get(k))

    def __setitem__(self, k, v):
        self.values[k] = v
        self.save()
