"""Data models for tags, cards and command results."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Optional


class Band(str, Enum):
    LF = "LF"       # 125 kHz
    HF = "HF"       # 13.56 MHz
    UNKNOWN = "?"


# Known tag technologies the app understands how to read / save / clone / emulate.
# `clone_to` is the writable carrier the official client uses to clone this tech.
@dataclass(frozen=True)
class TagTech:
    key: str
    band: Band
    label: str
    cloneable: bool = False
    clone_to: Optional[str] = None
    emulatable: bool = False


TECHS: dict[str, TagTech] = {
    # --- LF ---
    "em410x":   TagTech("em410x", Band.LF, "EM410x",      True, "T5577", True),
    "hid":      TagTech("hid",    Band.LF, "HID Prox",    True, "T5577", True),
    "indala":   TagTech("indala", Band.LF, "Indala",      True, "T5577", True),
    "awid":     TagTech("awid",   Band.LF, "AWID",        True, "T5577", True),
    "ioprox":   TagTech("ioprox", Band.LF, "ioProx",      True, "T5577", True),
    "paradox":  TagTech("paradox",Band.LF, "Paradox",     True, "T5577", True),
    "t55xx":    TagTech("t55xx",  Band.LF, "T5577",        True, "T5577", True),
    # --- HF ---
    "mfc":      TagTech("mfc",    Band.HF, "MIFARE Classic", True, "Magic gen1a/gen2", True),
    "mfu":      TagTech("mfu",    Band.HF, "MIFARE Ultralight", True, "Magic UL", True),
    "desfire":  TagTech("desfire",Band.HF, "MIFARE DESFire", False, None, False),
    "iclass":   TagTech("iclass", Band.HF, "HID iCLASS",   True, "iCLASS", True),
    "ntag":     TagTech("ntag",   Band.HF, "NTAG21x",      True, "Magic UL", True),
    "14a":      TagTech("14a",    Band.HF, "ISO14443-A",   False, None, False),
}


@dataclass
class Tag:
    """A saved card in the tag database (a 'slot')."""
    name: str
    tech: str                       # key into TECHS
    uid: str = ""
    # Technology-specific fields gathered at read time (facility code, card no, raw id, keys…)
    data: dict[str, Any] = field(default_factory=dict)
    # Path to a full dump file (e.g. a .bin / .json from `hf mf dump`) if captured.
    dump_path: Optional[str] = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    created: float = field(default_factory=time.time)
    favorite: bool = False

    @property
    def band(self) -> Band:
        return TECHS.get(self.tech, TagTech("?", Band.UNKNOWN, "?")).band

    @property
    def tech_label(self) -> str:
        return TECHS.get(self.tech, TagTech("?", Band.UNKNOWN, self.tech)).label

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Tag":
        known = {f: d[f] for f in cls.__dataclass_fields__ if f in d}
        return cls(**known)


@dataclass
class CommandResult:
    """Outcome of running a pm3 command."""
    command: str
    ok: bool
    raw: str                        # full stdout
    parsed: dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    duration: float = 0.0
