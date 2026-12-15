from pm5app.pm3 import parsers as P


def test_em410x():
    out = P.parse_lf_search("[+] EM 410x ID 1A2B3C4D5E\n[+] EM410x pattern found")
    assert out["tech"] == "em410x"
    assert out["uid"] == "1A2B3C4D5E"


def test_hid():
    txt = ("[+] HID Prox TAG ID: 2004a1b2c3 (12345) - Format len: 26 bit\n"
           "[+]     Facility Code: 101\n[+]     Card Number: 12345\n")
    out = P.parse_lf_search(txt)
    assert out["tech"] == "hid"
    assert out["facility"] == 101
    assert out["card"] == 12345


def test_hf_mfc():
    txt = "[+] UID: 04 A1 B2 C3\n[+] SAK: 08 [2]\n[+]   MIFARE Classic 1K\n"
    out = P.parse_hf_search(txt)
    assert out["tech"] == "mfc"
    assert out["uid"] == "04A1B2C3"
    assert out["sak"] == "08"


def test_tune():
    txt = ("[+] LF antenna: 22.34 V (tuned to 125 kHz)\n"
           "[+] LF optimal: 23.84 V (at 125 kHz)\n"
           "[+] HF antenna: 42.10 V (at 13.56 MHz)\n")
    out = P.parse_hw_tune(txt)
    assert round(out["lf_v"], 2) == 22.34
    assert round(out["hf_v"], 2) == 42.10


def test_strip_ansi():
    assert P.strip_ansi("\x1b[32mhi\x1b[0m") == "hi"


def test_mf_keys():
    txt = "[+] | 000 | FFFFFFFFFFFF | 1 |\n[+] Saved 1024 bytes to binary file `hf-mf-04A1B2C3-dump.bin`"
    out = P.parse_mf_keys(txt)
    assert "FFFFFFFFFFFF" in out["keys"]
    assert out["dump"] == "hf-mf-04A1B2C3-dump.bin"
