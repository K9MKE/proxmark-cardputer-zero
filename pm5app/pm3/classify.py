"""Card classification + clone/crack difficulty ratings.

A compact, curated security database. For each technology we rate, on a 1–5
scale (1 = trivial, 5 = infeasible), how hard it is to:

  * clone  — copy the credential onto a writable carrier you can present
  * crack  — defeat the card's cryptographic security (N/A if it has none)

plus the crypto used, the writable carrier, the known attacks, and a one-line
note. Ratings reflect the public state of the art; `assess()` can refine a
rating from live card details (e.g. MIFARE Classic with keys already recovered,
Ultralight EV1 with a password set).

Sources: public Proxmark/RFID research — Crypto1 (Nohl/Plötz; darkside,
nested, hardnested), iCLASS legacy key leak, DESFire/SEOS using AES.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# 1 = trivial … 5 = infeasible
DIFFICULTY_LABELS = {1: "Trivial", 2: "Easy", 3: "Moderate", 4: "Hard", 5: "Infeasible"}


@dataclass
class CardProfile:
    tech: str
    name: str
    band: str                     # LF / HF
    crypto: str                   # "None", "Crypto1 (broken)", "AES-128", …
    clone: int                    # 1-5
    crack: int                    # 1-5, 0 == not applicable (no security)
    carrier: str                  # writable target for cloning
    attacks: list[str] = field(default_factory=list)
    note: str = ""
    refs: list[str] = field(default_factory=list)


# Keyed by the TECHS key from models.py.
DB: dict[str, CardProfile] = {
    "em410x": CardProfile(
        "em410x", "EM410x", "LF", "None", clone=1, crack=0, carrier="T5577",
        attacks=["Read ID + rewrite (no auth)"],
        note="Read-only 40-bit ID, no security. Clone in seconds."),
    "hid": CardProfile(
        "hid", "HID Prox", "LF", "None", clone=1, crack=0, carrier="T5577",
        attacks=["Capture Wiegand, rewrite"],
        note="No crypto; facility code + card number only."),
    "indala": CardProfile(
        "indala", "Indala", "LF", "None", clone=1, crack=0, carrier="T5577",
        attacks=["Capture raw, rewrite"], note="No crypto."),
    "awid": CardProfile(
        "awid", "AWID", "LF", "None", clone=1, crack=0, carrier="T5577",
        attacks=["Capture Wiegand, rewrite"], note="No crypto."),
    "ioprox": CardProfile(
        "ioprox", "ioProx", "LF", "None", clone=1, crack=0, carrier="T5577",
        attacks=["Capture, rewrite"], note="No crypto."),
    "paradox": CardProfile(
        "paradox", "Paradox", "LF", "None", clone=2, crack=0, carrier="T5577",
        attacks=["Capture raw, rewrite"], note="No crypto; fixed format."),
    "t55xx": CardProfile(
        "t55xx", "T5577", "LF", "Optional password", clone=1, crack=2,
        carrier="itself",
        attacks=["Password bruteforce (lf t55xx bruteforce)"],
        note="Writable chip used as the LF clone target."),
    "mfc": CardProfile(
        "mfc", "MIFARE Classic", "HF", "Crypto1 (broken)", clone=2, crack=2,
        carrier="Magic gen1a/gen2",
        attacks=["darkside", "nested", "hardnested", "key dictionary", "autopwn"],
        note="Crypto1 is broken. Recover keys, dump, write to a magic card.",
        refs=["Nohl/Plötz Crypto1", "Proxmark hf mf autopwn"]),
    "mfu": CardProfile(
        "mfu", "MIFARE Ultralight", "HF", "None / pwd (EV1)", clone=2, crack=2,
        carrier="Magic UL / UID-writable",
        attacks=["Dump, write to magic UL", "EV1 password bruteforce"],
        note="Base UL has no crypto; EV1/NTAG add a 32-bit password."),
    "ntag": CardProfile(
        "ntag", "NTAG21x", "HF", "None / pwd", clone=2, crack=2,
        carrier="Magic UL",
        attacks=["Dump, rewrite", "Password bruteforce"],
        note="NDEF tags; optional 32-bit password protection."),
    "desfire": CardProfile(
        "desfire", "MIFARE DESFire", "HF", "3DES / AES-128", clone=5, crack=5,
        carrier="—",
        attacks=["No practical key recovery"],
        note="Strong AES/3DES. Not cloneable without the keys.",
        refs=["EV1/EV2/EV3 AES"]),
    "iclass": CardProfile(
        "iclass", "HID iCLASS legacy", "HF", "3DES + key diversification",
        clone=3, crack=3, carrier="iCLASS writable",
        attacks=["Legacy master key (leaked)", "loclass key recovery", "dump + restore"],
        note="Legacy uses a leaked master key. SE/SEOS are much harder.",
        refs=["loclass", "iCLASS legacy key leak"]),
    "14a": CardProfile(
        "14a", "ISO14443-A", "HF", "Varies", clone=3, crack=3, carrier="depends",
        attacks=["Depends on the specific chip"],
        note="Generic 14443-A; identify the exact chip to assess."),
}

SEOS = CardProfile(
    "seos", "HID SEOS", "HF", "AES-128 (Secure Identity Object)", clone=5, crack=5,
    carrier="—", attacks=["No practical attack"],
    note="Modern HID credential. Not cloneable.")


@dataclass
class Assessment:
    profile: CardProfile
    clone: int
    crack: int
    headline: str
    reasons: list[str]


def assess(tech: str, data: dict | None = None, has_dump: bool = False) -> Assessment:
    """Return a (possibly refined) assessment for a scanned/saved card."""
    data = data or {}
    prof = DB.get(tech, DB["14a"])
    clone, crack = prof.clone, prof.crack
    reasons: list[str] = []

    if tech == "mfc":
        if has_dump or data.get("keys_recovered"):
            clone = 1
            reasons.append("Keys already recovered — clone is now trivial.")
        else:
            reasons.append("Keys not yet recovered — run MIFARE autopwn first.")
    if tech in ("mfu", "ntag") and data.get("password_set"):
        crack = 3
        reasons.append("Password protection set — bruteforce needed.")
    if tech == "iclass" and str(data.get("variant", "")).lower() in ("se", "seos"):
        return Assessment(SEOS, SEOS.clone, SEOS.crack,
                          "Not cloneable (modern HID SEOS/SE).",
                          ["AES-128 secured; no practical attack."])
    if prof.crack == 0:
        reasons.append("No cryptographic security on this card.")

    if clone <= 1:
        headline = "Easy to clone."
    elif clone == 2:
        headline = "Cloneable with the right magic card."
    elif clone <= 4:
        headline = "Cloning is involved but possible."
    else:
        headline = "Not practically cloneable."

    return Assessment(prof, clone, crack, headline, reasons)
