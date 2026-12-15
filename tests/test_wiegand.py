from pm5app.pm3 import wiegand as W
from pm5app.pm3 import classify as K


def test_wiegand_roundtrip():
    enc = W.encode_h10301(101, 12345)
    dec = W.decode_h10301(enc["hex"])
    assert dec["fc"] == 101
    assert dec["cn"] == 12345
    assert dec["parity_ok"] is True


def test_wiegand_bounds():
    for fc, cn in ((256, 0), (0, 70000)):
        try:
            W.encode_h10301(fc, cn)
            assert False, "should have raised"
        except ValueError:
            pass


def test_classify_no_security():
    a = K.assess("em410x")
    assert a.profile.crack == 0
    assert a.clone == 1


def test_classify_mfc_refines_with_dump():
    base = K.assess("mfc")
    withdump = K.assess("mfc", has_dump=True)
    assert withdump.clone < base.clone  # recovered keys => easier


def test_classify_desfire_infeasible():
    a = K.assess("desfire")
    assert a.clone == 5 and a.crack == 5
