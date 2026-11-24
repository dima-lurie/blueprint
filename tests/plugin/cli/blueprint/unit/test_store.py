import json

import pytest

from tests.plugin.cli.blueprint.support import AUTH, UNIT, add_unit, edit_record, unit_file


def test_a_folder_named_like_a_unit_is_not_a_unit(repo, cli):
    cli("record", "create", stdin=AUTH)
    (repo / "blueprint" / "auth" / "D001.json").mkdir()
    code, reply = cli("record", "show", "auth")
    assert code == 0, reply
    assert reply["units"] == {}


def test_a_unit_file_holds_its_id_and_its_written_fields(repo, cli):
    cli("record", "create", stdin=AUTH)
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    cli("unit", "create", "auth", "--kind", "C", stdin=UNIT | {"of": "D001"})
    assert json.loads(unit_file(repo, "D001").read_text()) == {"id": "D001.01"} | UNIT
    assert json.loads(unit_file(repo, "C001").read_text()) == {"id": "C001.01"} | UNIT | {"of": "D001"}
    assert list(json.loads(unit_file(repo, "D001").read_text())) == ["id", "title", "statement", "why"]


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("{", "Invalid JSON"),
        ("[]", "input"),
        (json.dumps({"id": "D001.01"} | UNIT | {"title": "x" * 89}), "it has 89"),
        (json.dumps({"id": "D001.01"} | UNIT | {"extra": 1}), "extra:"),
        (json.dumps(UNIT), "id:"),
        (json.dumps({"id": "D001.1"} | UNIT), "id:"),
        (json.dumps({"id": "D001.01"} | UNIT | {"of": 3}), "of:"),
        (json.dumps({"id": "D002.01"} | UNIT), "id: D002.01 is not a revision of D001"),
        (json.dumps({"id": "C001.01"} | UNIT), "id: C001.01 is not a revision of D001"),
    ],
)
def test_a_unit_file_that_does_not_fit_the_model_is_refused_when_read(repo, cli, text, named):
    cli("record", "create", stdin=AUTH)
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    unit_file(repo, "D001").write_text(text)
    code, reply = cli("record", "show", "auth")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "D001.json: " in reply["message"]
    assert named in reply["message"]
    assert str(repo / "blueprint" / "auth") in reply["message"]
    assert "changed outside Blueprint" in reply["hint"]


def test_every_faulty_unit_file_is_named_in_one_refusal(repo, cli):
    cli("record", "create", stdin=AUTH)
    edit_record(repo, next_number={"D": 4, "C": 2, "R": 1})
    add_unit(repo, "D001")
    add_unit(repo, "D002", title="x" * 100, why="")
    unit_file(repo, "D003").write_text("not json")
    add_unit(repo, "C001", id="C001.01", of="D1")
    code, reply = cli("record", "show", "auth")
    assert code == 1
    message = reply["message"]
    for expected in ("D002.json: title:", "it has 100", "why:", "D003.json:", "C001.json: of:"):
        assert expected in message
    assert "D001.json" not in message


def test_a_hand_written_file_with_explicit_null_of_is_read_as_no_of(repo, cli):
    cli("record", "create", stdin=AUTH)
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", of=None)
    code, reply = cli("record", "show", "auth")
    assert code == 0, reply
    assert "of" not in reply["units"]["D001"]
