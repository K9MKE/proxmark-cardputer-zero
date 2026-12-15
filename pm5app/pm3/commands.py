"""Build real proxmark3 client command strings for read/clone/emulate/dump.

These mirror the RRG/Iceman client grammar. Kept in one place so the command
surface is auditable and easy to update as the client evolves.
"""
from __future__ import annotations

from .models import Tag

# --- search / detect --------------------------------------------------------
LF_SEARCH = "lf search"
HF_SEARCH = "hf search"
HW_TUNE = "hw tune"
HW_VERSION = "hw version"


def clone_command(tag: Tag) -> str | None:
    """Command to write `tag` onto a fresh writable carrier."""
    t, d, uid = tag.tech, tag.data, tag.uid
    if t == "em410x":
        return f"lf em 410x clone --id {uid}"
    if t == "hid":
        fc, cn = d.get("facility"), d.get("card")
        if fc is not None and cn is not None:
            return f"lf hid clone -w H10301 --fc {fc} --cn {cn}"
        return f"lf hid clone -r {uid}"
    if t == "indala":
        return f"lf indala clone --raw {uid}"
    if t == "awid":
        return f"lf awid clone --fmt 26 --fc {d.get('facility',0)} --cn {d.get('card',0)}"
    if t == "ioprox":
        return f"lf io clone --raw {uid}"
    if t == "paradox":
        return f"lf paradox clone --raw {uid}"
    if t == "t55xx":
        blk0 = d.get("block0")
        return f"lf t55xx write -b 0 -d {blk0}" if blk0 else None
    if t == "mfc":
        # Restore a full dump onto a magic (gen1a) card.
        if tag.dump_path:
            return f"hf mf restore --1k -f {tag.dump_path}"
        return None
    if t in ("mfu", "ntag"):
        if tag.dump_path:
            return f"hf mfu restore -f {tag.dump_path}"
        return None
    if t == "iclass":
        if tag.dump_path:
            return f"hf iclass restore -f {tag.dump_path} --first 6 --last 18 --ki 0"
        return None
    return None


def emulate_command(tag: Tag) -> str | None:
    """Command to make the Proxmark act as this tag."""
    t, d, uid = tag.tech, tag.data, tag.uid
    if t == "em410x":
        return f"lf em 410x sim --id {uid}"
    if t == "hid":
        fc, cn = d.get("facility"), d.get("card")
        if fc is not None and cn is not None:
            return f"lf hid sim -w H10301 --fc {fc} --cn {cn}"
        return f"lf hid sim -r {uid}"
    if t == "indala":
        return f"lf indala sim --raw {uid}"
    if t in ("awid", "ioprox", "paradox"):
        return f"lf {('io' if t=='ioprox' else t)} sim --raw {uid}"
    if t == "mfc":
        return f"hf mf sim --1k -u {uid}" + (f" -e" if tag.dump_path else "")
    if t in ("mfu", "ntag"):
        return f"hf mfu sim -t 7 -u {uid}"
    if t == "iclass":
        return f"hf iclass sim -t 3"
    return None


def dump_command(tag: Tag) -> str | None:
    """Command to read a full dump of the card currently on the antenna."""
    if tag.tech == "mfc":
        return "hf mf dump --1k"
    if tag.tech in ("mfu", "ntag"):
        return "hf mfu dump"
    if tag.tech == "iclass":
        return "hf iclass dump --ki 0"
    return None


def autopwn_command(size: str = "1k") -> str:
    """MIFARE Classic full key recovery + dump."""
    flag = {"mini": "--mini", "1k": "--1k", "2k": "--2k", "4k": "--4k"}.get(size, "--1k")
    return f"hf mf autopwn {flag}"


def sniff_command(band: str) -> str:
    return "lf sniff" if band == "LF" else "hf 14a sniff"
