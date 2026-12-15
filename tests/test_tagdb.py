from pm5app.db.tagdb import TagDB
from pm5app.pm3.models import Tag


def test_crud_roundtrip(tmp_path):
    db = TagDB(tmp_path / "t.json")
    t = db.add(Tag(name="Office", tech="em410x", uid="1A2B3C4D5E"))
    assert len(db) == 1
    # reload from disk
    db2 = TagDB(tmp_path / "t.json")
    assert len(db2) == 1
    assert db2.tags[0].name == "Office"
    assert db2.tags[0].band.value == "LF"
    # favorite + delete
    db2.toggle_favorite(t.id)
    assert db2.get(t.id).favorite is True
    assert db2.remove(t.id) is True
    assert len(db2) == 0


def test_export_import(tmp_path):
    db = TagDB(tmp_path / "t.json")
    db.add(Tag(name="A", tech="mfc", uid="04A1B2C3"))
    db.add(Tag(name="B", tech="hid", uid="2004"))
    exp = tmp_path / "exp.json"
    assert db.export_to(exp) == 2
    db2 = TagDB(tmp_path / "other.json")
    assert db2.import_from(exp) == 2
    assert {t.name for t in db2.tags} == {"A", "B"}
