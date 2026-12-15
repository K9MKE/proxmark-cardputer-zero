"""A simulated Proxmark that emits realistic `proxmark3` client output.

Enough fidelity that every screen and workflow in the app can be exercised
without hardware. It keeps a tiny amount of state: which virtual card is
"presented" to the antenna, a rotating set of sample cards, and antenna
voltages that wobble a little each read.
"""
from __future__ import annotations

import random
import time

from .models import CommandResult

# A few believable sample cards the simulator cycles through on each read.
_LF_CARDS = [
    {"tech": "em410x", "out": "\n[+] EM 410x ID 1A2B3C4D5E\n[+] EM410x pattern found\n"
                              "[=] Possible de-scramble patterns\n[+]  Unique TAG ID: 582c4d3b58\n"},
    {"tech": "hid", "out": "\n[+] HID Prox TAG ID: 2004a1b2c3 (12345) - Format len: 26 bit\n"
                           "[+]     Facility Code: 101\n[+]     Card Number: 12345\n"
                           "[+]     Format: H10301 (26-bit)\n"},
    {"tech": "indala", "out": "\n[+] Indala (len 64) Raw: 80000000a0708c3f\n"
                              "[+]     UID: a0708c3f\n"},
]
_HF_CARDS = [
    {"tech": "mfc", "out": "\n[+] UID: 04 A1 B2 C3\n[+] ATQA: 00 04\n[+] SAK: 08 [2]\n"
                           "[=] Possible types:\n[+]   MIFARE Classic 1K\n"},
    {"tech": "mfu", "out": "\n[+] UID: 04 5F 2A 9B C1 80 00\n[+] ATQA: 00 44\n[+] SAK: 00 [2]\n"
                           "[+]   MIFARE Ultralight / NTAG\n"},
    {"tech": "iclass", "out": "\n[+] CSN: 0102030405060708\n[+]   HID iCLASS legacy\n"},
]


class MockPM3:
    def __init__(self):
        self._lf_i = 0
        self._hf_i = 0
        self._cloned = set()

    def run(self, command: str) -> CommandResult:
        time.sleep(random.uniform(0.25, 0.8))  # feel like real RF latency
        cmd = command.strip().lower()
        raw, parsed, ok = self._dispatch(cmd)
        return CommandResult(command, ok, raw, parsed=parsed,
                             duration=random.uniform(0.3, 0.9))

    # -- routing -----------------------------------------------------------
    def _dispatch(self, cmd: str):
        if cmd.startswith("hw version") or cmd == "hw status":
            return (self._version(), {"platform": "PM5", "firmware": "v4.20469 PM5 (sim)"}, True)
        if cmd.startswith("hw tune"):
            return (self._tune(), {}, True)
        if cmd.startswith("lf search"):
            card = _LF_CARDS[self._lf_i % len(_LF_CARDS)]
            self._lf_i += 1
            return (f"[=] Running LF search...\n{card['out']}"
                    f"[+] Valid {card['tech'].upper()} found!\n", {}, True)
        if cmd.startswith("hf search"):
            card = _HF_CARDS[self._hf_i % len(_HF_CARDS)]
            self._hf_i += 1
            return (f"[=] Searching for known HF tags...\n{card['out']}"
                    f"[+] Valid ISO14443-A tag found\n", {}, True)
        if "clone" in cmd:
            self._cloned.add(cmd)
            return ("[=] Preparing to clone...\n[+] Writing block 0...\n"
                    "[+] Writing block 1...\n[+] Writing block 2...\n"
                    "[+] Done! Cloned to T5577 / magic card\n"
                    "[=] Verify with a read.\n", {}, True)
        if "autopwn" in cmd:
            return (self._autopwn(), {}, True)
        if cmd.startswith("hf mf chk") or "nested" in cmd or "darkside" in cmd:
            return (self._autopwn(partial=True), {}, True)
        if "ndefread" in cmd or cmd.startswith("nfc ndef"):
            return ("[=] Reading NDEF...\n[+] NDEF message (1 record)\n"
                    "[+]   Type: URI\n[+]   URL: https://proxmark.com\n"
                    "[+] NDEF parsed OK\n", {}, True)
        if cmd.startswith("hf 14a info"):
            return ("[+] UID: 04 A1 B2 C3\n[+] ATQA: 00 04  SAK: 08\n"
                    "[+] MIFARE Classic 1K\n[#] Magic capabilities: Gen 1a "
                    "(backdoor commands supported)\n", {}, True)
        if "sim" in cmd:
            return ("[=] Starting simulation...\n[+] Emulating tag. Press button or "
                    "send a command to stop.\n[#] 1 reader auth attempt seen\n"
                    "[+] Simulation stopped.\n", {}, True)
        if "sniff" in cmd:
            return (self._sniff(), {}, True)
        if cmd.startswith("hf mf dump") or cmd.startswith("hf mfu dump"):
            path = f"hf-mf-04A1B2C3-dump.bin"
            return (f"[+] Reading sectors...\n[+] Dumped 16 sectors\n"
                    f"[+] Saved 1024 bytes to binary file `{path}`\n", {"dump": path}, True)
        if cmd.startswith("lf t55") or "t55xx detect" in cmd:
            return ("[+] Chip Type: T55x7\n[+] Modulation: ASK\n[+] Bit Rate: RF/64\n"
                    "[+] Block0: 00148040\n", {}, True)
        if cmd.startswith("data "):
            return ("[+] saved to data.pm3\n", {}, True)
        if cmd.startswith("rem "):
            return ("", {}, True)
        if cmd in ("quit", "exit"):
            return ("bye\n", {}, True)
        # Generic echo for the raw console.
        return (f"[=] (simulator) ran: {cmd}\n[+] ok\n", {}, True)

    # -- canned outputs ----------------------------------------------------
    def _version(self):
        return ("\n[ Proxmark RFID instrument ]\n\n"
                " [ CLIENT ]\n  client: RRG/Iceman/master\n\n"
                " [ ARM ]\n  bootrom: v4.20469\n  os: v4.20469 PM5 (sim)\n\n"
                " [ Hardware ]\n  --= uC: AT32F435 (288 MHz)\n"
                "  --= FPGA: Gowin\n  --= Platform: PM5\n")

    def _tune(self):
        lf = 22.0 + random.uniform(-3, 3)
        lfo = 125.0
        hf = 42.0 + random.uniform(-4, 4)
        return (f"[=] Measuring antenna characteristics, press button to stop...\n"
                f"[+] LF antenna: {lf:0.2f} V (tuned to {lfo:.0f} kHz)\n"
                f"[+] LF optimal: {lf+1.5:0.2f} V (at 125 kHz)\n"
                f"[+] HF antenna: {hf:0.2f} V (at 13.56 MHz)\n"
                f"[+] Field detector: LF present, HF present\n")

    def _autopwn(self, partial=False):
        keys = ["FFFFFFFFFFFF", "A0A1A2A3A4A5", "D3F7D3F7D3F7", "000000000000"]
        rows = "\n".join(
            f"[+] | {i:03d} | {random.choice(keys)} | 1 | {random.choice(keys)} | 1 |"
            for i in range(16 if not partial else 6))
        path = "hf-mf-04A1B2C3-dump.bin"
        tail = "" if partial else (f"\n[+] Found all keys\n"
                                   f"[+] Saved 1024 bytes to binary file `{path}`\n"
                                   f"[+] Dump written, ready to clone\n")
        return (f"[=] MIFARE Classic autopwn\n[=] Running nested/hardnested attack...\n"
                f"[+] sec | key A | res | key B | res |\n{rows}{tail}\n")

    def _sniff(self):
        return ("[=] Sniffing... present cards/reader, press button to stop\n"
                "[#] 128 bytes captured\n[+] Trace saved. Use `trace list` to view.\n"
                "[+] Reader -> Tag: 26 (REQA)\n[+] Tag -> Reader: 04 00 (ATQA)\n"
                "[+] Reader -> Tag: 93 20 (anti-collision)\n")
