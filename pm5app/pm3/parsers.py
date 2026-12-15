"""Parse output from the official proxmark3 client into structured data.

The client's text output is reasonably stable across versions for the common
read commands. We keep the parsers defensive: unknown lines are ignored and a
partial parse is better than a crash on a live rig.
"""
from __future__ import annotations

import re
from typing import Any

# ANSI escape sequences the client emits for colour.
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text: str) -> str:
    return _ANSI.sub("", text)


def _find(pattern: str, text: str, group: int = 1, flags=re.I) -> str | None:
    m = re.search(pattern, text, flags)
    return m.group(group).strip() if m else None


def parse_lf_search(text: str) -> dict[str, Any]:
    """Parse `lf search` output -> {tech, uid, fields...}."""
    t = strip_ansi(text)
    out: dict[str, Any] = {}

    # EM410x:  "EM 410x ID 1A2B3C4D5E"
    uid = _find(r"EM\s*410x.*?ID\s+([0-9A-F]+)", t)
    if uid:
        out.update(tech="em410x", uid=uid)
        return out

    # HID Prox: "HID Prox TAG ID: 2004#### (####) - Format..."  + FC/CN
    if re.search(r"HID\s+Prox", t, re.I):
        out["tech"] = "hid"
        out["uid"] = _find(r"HID.*?TAG ID:\s*([0-9A-Fa-f]+)", t) or ""
        fc = _find(r"Facility\s*Code:?\s*(\d+)", t) or _find(r"\bFC:\s*(\d+)", t)
        cn = _find(r"Card\s*Number:?\s*(\d+)", t) or _find(r"\bCN:\s*(\d+)", t)
        fmt = _find(r"Format(?:\s*len)?:?\s*([^\n]+)", t)
        if fc: out["facility"] = int(fc)
        if cn: out["card"] = int(cn)
        if fmt: out["format"] = fmt
        return out

    # Indala
    if re.search(r"Indala", t, re.I):
        out["tech"] = "indala"
        out["uid"] = _find(r"Indala.*?(?:ID|UID)[:\s]+([0-9A-Fa-f]+)", t) or ""
        return out

    for key, pat in (("awid", "AWID"), ("ioprox", "ioProx"),
                     ("paradox", "Paradox")):
        if re.search(pat, t, re.I):
            out["tech"] = key
            out["uid"] = _find(rf"{pat}.*?(?:ID|UID)[:\s]+([0-9A-Fa-f]+)", t) or ""
            return out

    # T5577 is the writable chip itself
    if re.search(r"T55(x7|77)|T5577", t, re.I):
        out["tech"] = "t55xx"
    return out


def parse_hf_search(text: str) -> dict[str, Any]:
    """Parse `hf search` output."""
    t = strip_ansi(text)
    out: dict[str, Any] = {}

    uid = _find(r"\bUID:\s*([0-9A-F ]+)", t)
    if uid:
        out["uid"] = uid.replace(" ", "")

    if re.search(r"MIFARE\s+Classic", t, re.I):
        out["tech"] = "mfc"
        size = _find(r"(1K|4K|2K|Mini)", t)
        if size: out["size"] = size
    elif re.search(r"MIFARE\s+Ultralight", t, re.I):
        out["tech"] = "mfu"
    elif re.search(r"DESFire", t, re.I):
        out["tech"] = "desfire"
    elif re.search(r"iCLASS", t, re.I):
        out["tech"] = "iclass"
    elif re.search(r"NTAG", t, re.I):
        out["tech"] = "ntag"
    elif re.search(r"ISO\s*14443[- ]?A|ISO14443A", t, re.I):
        out["tech"] = "14a"

    sak = _find(r"\bSAK:\s*([0-9A-F]+)", t)
    atqa = _find(r"\bATQA:\s*([0-9A-F ]+)", t)
    if sak: out["sak"] = sak
    if atqa: out["atqa"] = atqa.replace(" ", "")
    return out


def parse_battery(text: str) -> dict[str, Any]:
    """Pull the Proxmark/BWM battery from `hw status` (or a warning line).

    PM5 prints e.g. "Battery: 4100 mV / 95 %", and on a dying pack a line like
    "critical battery 3315 mV / 1% - powering off". Returns {mv, pct, critical}
    with whatever it can find; empty dict if no battery info present.
    """
    t = strip_ansi(text)
    out: dict[str, Any] = {}
    mv = _find(r"(\d{3,5})\s*mV", t)
    pct = _find(r"(\d{1,3})\s*%", t)
    if mv:
        out["mv"] = int(mv)
    if pct:
        out["pct"] = int(pct)
    if re.search(r"critical\s+batt|powering\s+off|low\s+batt", t, re.I):
        out["critical"] = True
    # Treat a very low pack as critical even without the word.
    if out.get("pct") is not None and out["pct"] <= 5:
        out["critical"] = True
    elif out.get("mv") is not None and out["mv"] <= 3400 and "mv" in out:
        out["critical"] = True
    return out


def parse_hw_tune(text: str) -> dict[str, Any]:
    """Parse `hw tune` antenna voltages."""
    t = strip_ansi(text)
    out: dict[str, Any] = {}
    lf = _find(r"LF antenna:\s*([\d.]+)\s*V", t)
    lf_opt = _find(r"LF optimal:\s*([\d.]+)\s*V", t)
    hf = _find(r"HF antenna:\s*([\d.]+)\s*V", t)
    if lf: out["lf_v"] = float(lf)
    if lf_opt: out["lf_opt_v"] = float(lf_opt)
    if hf: out["hf_v"] = float(hf)
    return out


def parse_mf_keys(text: str) -> dict[str, Any]:
    """Parse recovered keys from `hf mf autopwn` / chk output."""
    t = strip_ansi(text)
    keys = re.findall(r"\b([0-9A-Fa-f]{12})\b", t)
    found = len(re.findall(r"\|\s*\d+\s*\|\s*[0-9A-Fa-f]{12}", t))
    # Filename appears quoted/backticked and ends in a known dump extension.
    dump = _find(r"[`'\"]?([^\s`'\"]+\.(?:bin|json|eml))[`'\"]?", t)
    return {"keys": list(dict.fromkeys(keys)), "sectors_found": found, "dump": dump}


def parse_version(text: str) -> dict[str, Any]:
    t = strip_ansi(text)
    out = {}
    plat = _find(r"\[\s*Hardware\s*\].*?\n.*?([A-Za-z0-9_]+)\s", t)
    fw = _find(r"os:\s*([^\n]+)", t) or _find(r"firmware.*?([0-9][^\s]+)", t)
    if "PM5" in t or "PM3" in t:
        out["platform"] = "PM5" if "PM5" in t else "PM3"
    if fw: out["firmware"] = fw
    return out
