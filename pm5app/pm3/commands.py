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


# --- Magic-card tools (Chameleon GO "Write" tab) ----------------------------
def set_uid_command(uid: str, kind: str = "classic", sak: str = "", atqa: str = "") -> str | None:
    """Write a new UID to a *magic* card.

    kind="classic" -> MIFARE Classic gen1a/gen2 magic (hf mf csetuid)
    kind="ul"      -> magic Ultralight / NTAG (hf mfu setuid)
    """
    uid = (uid or "").replace(" ", "")
    if not uid:
        return None
    if kind == "ul":
        return f"hf mfu setuid -u {uid}"
    cmd = f"hf mf csetuid -u {uid}"
    if atqa:
        cmd += f" -a {atqa.replace(' ', '')}"
    if sak:
        cmd += f" -s {sak.replace(' ', '')}"
    return cmd


def magic_check_command() -> str:
    """Detect what kind of magic/backdoor card is on the antenna."""
    return "hf mf info"


def gen4_config_command() -> str:
    """Read a Gen4 (GTU/UMC) magic card's configuration."""
    return "hf mf gdmcfg"


def uscuid_config_command() -> str:
    """Read a USCUID-UL (magic Ultralight) card's configuration."""
    return "hf mfu info"


def gen1a_repair_command() -> str:
    """Rewrite block 0 on a bricked gen1a magic card to make it sane again."""
    return "hf mf cwipe"


# --- Key recovery (Chameleon GO "Tools" tab) --------------------------------
def mfkey32_command() -> str:
    """Capture a reader's key by emulating a card (collect nonces then crack).

    The Proxmark emulates a MIFARE Classic; present it to the target reader,
    then it computes the key the reader used (MFKey32).
    """
    return "hf mf sim --1k -i -x"


def hardnested_command(blk: int = 0, key: str = "FFFFFFFFFFFF",
                       keytype: str = "a", tblk: int = 4, tkeytype: str = "a") -> str:
    """Recover a key for a hardened (EV1) MIFARE Classic sector."""
    return (f"hf mf hardnested --blk {blk} -{keytype} -k {key} "
            f"--tblk {tblk} --t{tkeytype}")


def key_dictionary_command(size: str = "1k") -> str:
    """Try the built-in key dictionaries against every sector."""
    flag = {"mini": "--mini", "1k": "--1k", "2k": "--2k", "4k": "--4k"}.get(size, "--1k")
    return f"hf mf chk {flag} --dict mfc_default_keys"


# --- Low-frequency toolbox (Chameleon GO "Tools" tab) -----------------------
def lf_toolbox_command(action: str) -> str | None:
    return {
        "scan":     "lf search",
        "sniff":    "lf sniff",
        "em4x05":   "lf em 4x05 info",
        "em4x69":   "lf em 4x50 info",
        "idteck":   "lf idteck reader",
        "t5_clean": "lf t55xx wipe",     # T5577 password cleaner / reset
        "t5_detect": "lf t55xx detect",
    }.get(action)


# --- NDEF (Chameleon GO "Write" tab) ----------------------------------------
def ndef_read_command() -> str:
    return "hf mfu ndefread"


def ndef_write_url_command(url: str) -> str | None:
    url = (url or "").strip()
    if not url:
        return None
    # Writes an NDEF URI record to an NTAG/UL on the antenna.
    return f'hf mfu ndefformat && hf mfu wrbl -b 4 -d {url}'


# ---------------------------------------------------------------------------
# Honest Chameleon-GO -> Proxmark5 feature map. `support` is one of:
#   "full"         works the same on PM5
#   "different"    PM5 does the equivalent a different way (note says how)
#   "experimental" exists but is advanced / may not work on every card
#   "none"         no PM5/firmware equivalent — we say so instead of faking it
FEATURE_MAP = {
    "slots": dict(support="different",
                  note="PM5 has no persistent emulation slots like a Chameleon. "
                       "Saved cards live in the Library; emulation is live over "
                       "the link via `hf mf sim` / `lf ... sim` while connected."),
    "scan_nearby": dict(support="different",
                        note="PM5 reads the card on its own antenna (`hf/lf search`); "
                             "it can't passively list nearby cards like a phone's NFC."),
    "read": dict(support="full", note="`hf search` / `lf search`."),
    "clone": dict(support="full", note="Writes to a blank/magic carrier (T5577, magic MFC/UL)."),
    "set_uid": dict(support="full", note="Magic cards only (`hf mf csetuid` / `hf mfu setuid`)."),
    "magic_check": dict(support="full", note="`hf mf info` identifies magic/backdoor type."),
    "gen4": dict(support="experimental",
                 note="Gen4/GTU config via `hf mf gdm*` — advanced, card-dependent."),
    "uscuid": dict(support="experimental",
                   note="USCUID-UL config is read-only here (`hf mfu info`)."),
    "ndef": dict(support="full", note="`hf mfu ndefread` / write to NTAG/UL."),
    "mfkey32": dict(support="experimental",
                    note="Capture a reader's key by emulating a card then cracking "
                         "(MFKey32). Needs the reader to authenticate to the PM5."),
    "mfkey64": dict(support="experimental",
                    note="Recover a key from a sniffed reader<->card trace (MFKey64)."),
    "hardnested": dict(support="experimental",
                       note="`hf mf hardnested` — works but slow on the CM0's CPU."),
    "key_dict": dict(support="full", note="`hf mf chk` against the key dictionaries."),
    "autopwn": dict(support="full", note="`hf mf autopwn` — full recover + dump."),
    "lf_toolbox": dict(support="full", note="EM4x05/4x50, IDTECK, T5577 reset, LF sniff/scan."),
    "emu_trace": dict(support="full", note="`trace list` after a sniff/sim."),
    "console": dict(support="full", note="Raw pm3 command line — every client command."),
}
