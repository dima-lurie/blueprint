import io
import json
from pathlib import Path

import pytest

from blueprint import record
from blueprint.main import main

AUTH = {"name": "Sign-in", "short_name": "auth", "types": ["code"]}
COUNTERS = {"D": 1, "C": 1, "R": 1}


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def cli(capsys, monkeypatch):
    def call(*argv: str, stdin: object = None) -> tuple[int, dict]:
        text = stdin if isinstance(stdin, str) else json.dumps(stdin)
        monkeypatch.setattr("sys.stdin", io.StringIO(text))
        code = main(list(argv))
        out = capsys.readouterr().out
        assert out.count("\n") == 1, "a reply is exactly one line"
        return code, json.loads(out)

    return call


def record_file(repo: Path, short_name: str = "auth") -> Path:
    return repo / "blueprint" / short_name / "record.json"


def edit_record(repo: Path, **changes: object) -> None:
    path = record_file(repo)
    path.write_text(json.dumps(json.loads(path.read_text()) | changes))


def add_unit(repo: Path, unit: str) -> None:
    (repo / "blueprint" / "auth" / f"{unit}.json").write_text(json.dumps({"title": f"unit {unit}"}))


def test_a_created_record_is_returned_by_show(repo, cli):
    code, created = cli("record", "create", stdin=AUTH)
    assert code == 0, created
    expected = AUTH | {
        "status": "planned",
        "parent": None,
        "components": [],
        "schema_version": 1,
        "next_number": COUNTERS,
    }
    assert created["record"] == expected
    assert json.loads(record_file(repo).read_text()) == expected

    code, shown = cli("record", "show", "auth")
    assert code == 0
    assert shown["record"] == expected
    assert shown["units"] == {}


def test_every_reply_names_the_folder_it_acted_on(repo, cli):
    _, created = cli("record", "create", stdin=AUTH)
    _, shown = cli("record", "show", "auth")
    assert created["folder"] == shown["folder"] == str(repo / "blueprint" / "auth")


def test_the_repository_is_found_from_a_folder_inside_it(repo, cli, monkeypatch):
    inside = repo / "src" / "deep"
    inside.mkdir(parents=True)
    monkeypatch.chdir(inside)
    code, _ = cli("record", "create", stdin=AUTH)
    assert code == 0
    assert record_file(repo).is_file()


@pytest.mark.parametrize("argv", [["record", "create"], ["record", "show", "auth"]])
def test_outside_a_git_repository_is_an_environment_error(tmp_path, monkeypatch, cli, argv):
    monkeypatch.chdir(tmp_path)
    code, reply = cli(*argv, stdin=AUTH)
    assert code == 1
    assert reply["error"] == "environment"
    assert not (tmp_path / "blueprint").exists()


def test_creating_the_same_record_twice_is_a_conflict(repo, cli):
    cli("record", "create", stdin=AUTH)
    before = record_file(repo).read_text()
    code, reply = cli("record", "create", stdin=AUTH | {"name": "Another"})
    assert code == 1
    assert reply["error"] == "conflict"
    assert "record show auth" in reply["hint"]
    assert record_file(repo).read_text() == before


def test_every_failing_field_is_named_at_once_and_nothing_is_written(repo, cli):
    code, reply = cli("record", "create", stdin={"name": "x" * 81, "short_name": "../Auth", "types": []})
    assert code == 1
    assert reply["error"] == "invalid_input"
    for expected in ("name:", "at most 80", "it has 81", "short_name:", "types:"):
        assert expected in reply["message"]
    assert not (repo / "blueprint").exists()


@pytest.mark.parametrize(
    ("new", "named"),
    [
        (AUTH | {"next_number": {"D": 5, "C": 1, "R": 1}}, "next_number"),
        (AUTH | {"schema_version": 1}, "schema_version"),
        (AUTH | {"status": "done"}, "status"),
        (AUTH | {"components": ["cli"]}, "components"),
        (AUTH | {"types": ["system"], "components": ["cli", "cli"]}, "components"),
        (AUTH | {"types": ["system"], "components": ["auth"]}, "components"),
        (AUTH | {"parent": "auth"}, "parent"),
        (AUTH | {"types": ["code", "code"]}, "types"),
        ([AUTH], "input"),
    ],
)
def test_a_field_the_caller_may_not_set_or_set_wrongly_is_refused(repo, cli, new, named):
    code, reply = cli("record", "create", stdin=new)
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert f"{named}:" in reply["message"]


def test_input_that_is_not_json_is_refused(repo, cli):
    code, reply = cli("record", "create", stdin="name: auth")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "record schema" in reply["hint"]


def test_a_system_lists_components_that_have_no_record_yet(repo, cli):
    system = {"name": "Blueprint", "short_name": "blueprint", "types": ["system"], "components": ["cli"]}
    code, reply = cli("record", "create", stdin=system)
    assert code == 0, reply
    assert reply["record"]["components"] == ["cli"]


def test_a_parent_has_to_exist(repo, cli):
    child = {"name": "The CLI", "short_name": "cli", "types": ["code"], "parent": "blueprint"}
    code, reply = cli("record", "create", stdin=child)
    assert code == 1
    assert reply["error"] == "not_found"
    assert not record_file(repo, "cli").exists()

    cli("record", "create", stdin={"name": "Blueprint", "short_name": "blueprint", "types": ["system"]})
    code, reply = cli("record", "create", stdin=child)
    assert code == 0, reply
    assert reply["record"]["parent"] == "blueprint"


def test_a_missing_record_is_not_found_and_the_hint_lists_the_ones_there(repo, cli):
    cli("record", "create", stdin=AUTH)
    code, reply = cli("record", "show", "billing")
    assert code == 1
    assert reply["error"] == "not_found"
    assert "auth" in reply["hint"]


@pytest.mark.parametrize("name", ["../auth", "Auth", "a/b", ".git", "auth\n"])
def test_a_name_that_could_leave_the_records_folder_is_refused(repo, cli, name):
    code, reply = cli("record", "show", name)
    assert code == 1
    assert reply["error"] == "invalid_input"


@pytest.mark.parametrize(
    "argv",
    [
        ["record", "show"],
        ["record", "show", "auth", "D001"],
        ["record", "show", "auth", "--unit"],
        ["record", "show", "auth", "--unit", "--unit"],
        ["record", "show", "auth", "--unit=D001"],
        ["record", "show", "auth", "-u", "D001"],
        ["record", "show", "auth", "--uni", "D001"],
        ["record", "create", "auth"],
        ["record", "schema", "auth"],
    ],
)
def test_arguments_have_one_spelling(repo, cli, argv):
    cli("record", "create", stdin=AUTH)
    code, reply = cli(*argv, stdin=AUTH)
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "Run it as: blueprint record" in reply["hint"]


@pytest.mark.parametrize(
    ("changes", "named"),
    [
        ({"status": "done"}, "status"),
        ({"next_number": {"D": 1, "C": 1}}, "next_number"),
        ({"next_number": {"D": 0, "C": 1, "R": 1}}, "next_number.D"),
        ({"schema_version": "one"}, "schema_version"),
        ({"short_name": "billing"}, "short_name"),
        ({"extra": 1}, "extra"),
    ],
)
def test_a_malformed_record_file_is_refused_with_a_hint_naming_the_field(repo, cli, changes, named):
    cli("record", "create", stdin=AUTH)
    edit_record(repo, **changes)
    code, reply = cli("record", "show", "auth")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert named in reply["hint"]
    assert "blueprint/auth/record.json" in reply["message"]


def test_a_record_file_that_is_not_json_is_refused(repo, cli):
    cli("record", "create", stdin=AUTH)
    record_file(repo).write_text("{")
    code, reply = cli("record", "show", "auth")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "blueprint/auth/record.json" in reply["message"]


def test_a_record_from_a_newer_blueprint_asks_for_an_update(repo, cli):
    cli("record", "create", stdin=AUTH)
    edit_record(repo, schema_version=2, something_new=True)
    code, reply = cli("record", "show", "auth")
    assert code == 1
    assert reply["error"] == "environment"
    assert "update" in reply["hint"]


def test_show_returns_all_units_or_only_the_ones_asked_for(repo, cli):
    cli("record", "create", stdin=AUTH)
    edit_record(repo, next_number={"D": 11, "C": 3, "R": 1})
    for unit in ("D010", "D002", "C002"):
        add_unit(repo, unit)
    (repo / "blueprint" / "auth" / "notes.json").write_text("{}")

    _, whole = cli("record", "show", "auth")
    assert list(whole["units"]) == ["C002", "D002", "D010"]
    assert whole["units"]["D002"] == {"title": "unit D002"}

    code, some = cli("record", "show", "auth", "--unit", "D010", "--unit", "C002")
    assert code == 0
    assert list(some["units"]) == ["D010", "C002"]


def test_asking_for_a_unit_that_is_not_there_names_it_and_the_ones_that_are(repo, cli):
    cli("record", "create", stdin=AUTH)
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001")
    code, reply = cli("record", "show", "auth", "--unit", "D001", "--unit", "D007")
    assert code == 1
    assert reply["error"] == "not_found"
    assert "D007" in reply["message"]
    assert "D001" in reply["hint"]


@pytest.mark.parametrize("unit", ["D1", "X001", "../record", "D001.json", "d001"])
def test_a_malformed_unit_id_is_refused(repo, cli, unit):
    cli("record", "create", stdin=AUTH)
    code, reply = cli("record", "show", "auth", "--unit", unit)
    assert code == 1
    assert reply["error"] == "invalid_input"


def test_a_counter_at_or_below_an_existing_unit_is_a_conflict(repo, cli):
    cli("record", "create", stdin=AUTH)
    add_unit(repo, "C001")
    code, reply = cli("record", "show", "auth")
    assert code == 1
    assert reply["error"] == "conflict"
    assert "next_number.C has to be 2" in reply["hint"]


def test_a_number_is_not_handed_out_twice(repo, cli):
    cli("record", "create", stdin=AUTH)
    taken = [record.take_number(repo, "auth", record.Kind.DECISION) for _ in range(3)]
    assert taken == [1, 2, 3]
    assert record.take_number(repo, "auth", record.Kind.CONSTRAINT) == 1

    _, shown = cli("record", "show", "auth")
    assert shown["record"]["next_number"] == {"D": 4, "C": 2, "R": 1}


def test_the_counter_is_saved_before_the_number_is_returned(repo, cli, monkeypatch):
    cli("record", "create", stdin=AUTH)

    def fail(path: Path, data: object) -> None:
        raise OSError

    monkeypatch.setattr(record, "write_json", fail)
    with pytest.raises(OSError):
        record.take_number(repo, "auth", record.Kind.DECISION)
    monkeypatch.undo()
    monkeypatch.chdir(repo)
    assert record.take_number(repo, "auth", record.Kind.DECISION) == 1


def test_the_schema_holds_only_the_fields_the_caller_writes(cli):
    code, reply = cli("record", "schema")
    assert code == 0
    fields = reply["schema"]["properties"]
    assert set(fields) == {"name", "short_name", "types", "status", "parent", "components"}
    assert all("description" in field for field in fields.values())
    assert reply["schema"]["properties"]["name"]["maxLength"] == 80
