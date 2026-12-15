"""Wiegand encode/decode for the common HID H10301 26-bit format.

26-bit layout:  [EP][ 8-bit FC ][ 16-bit CN ][OP]
  EP = even parity over the first 12 data bits (FC + top 4 of CN)
  OP = odd  parity over the last 12 data bits (bottom 12 of CN)
"""
from __future__ import annotations


def _parity(bits: int, even: bool) -> int:
    ones = bin(bits).count("1")
    p = ones & 1
    return p if not even else p ^ 0  # even parity bit makes total even


def encode_h10301(fc: int, cn: int) -> dict:
    """Return the 26-bit value and hex for a facility code + card number."""
    if not (0 <= fc <= 0xFF):
        raise ValueError("Facility code must be 0–255")
    if not (0 <= cn <= 0xFFFF):
        raise ValueError("Card number must be 0–65535")
    data = (fc << 16) | cn                  # 24 data bits
    top12 = (data >> 12) & 0xFFF            # for even parity
    bot12 = data & 0xFFF                    # for odd parity
    ep = bin(top12).count("1") & 1          # even parity -> make count even
    op = (bin(bot12).count("1") & 1) ^ 1    # odd parity -> make count odd
    value = (ep << 25) | (data << 1) | op
    return {"fc": fc, "cn": cn, "bits": 26, "value": value,
            "hex": f"{value:07X}", "binary": f"{value:026b}"}


def decode_h10301(hexstr: str) -> dict:
    """Decode a 26-bit Wiegand hex value back to FC + CN (+ parity check)."""
    value = int(hexstr.strip().replace("0x", ""), 16)
    ep = (value >> 25) & 1
    op = value & 1
    data = (value >> 1) & 0xFFFFFF
    fc = (data >> 16) & 0xFF
    cn = data & 0xFFFF
    top12 = (data >> 12) & 0xFFF
    bot12 = data & 0xFFF
    ep_ok = ep == (bin(top12).count("1") & 1)
    op_ok = op == ((bin(bot12).count("1") & 1) ^ 1)
    return {"fc": fc, "cn": cn, "bits": 26, "value": value,
            "parity_ok": ep_ok and op_ok}
