from blueprint import repo as repo_module
from blueprint.record import store
from blueprint.unit.model import Kind
from pathlib import Path
import pytest
import subprocess
import sys
from tests.plugin.cli.blueprint.support import AUTH, CLI, SYSTEM, add_unit, edit_record, record_file


def test_a_created_record_file_can_be_read_like_any_other_file(repo, cli):
    cli("record", "create", stdin=AUTH)
    plain = repo / "plain"
    plain.write_text("")
    assert record_file(repo).stat().st_mode == plain.stat().st_mode
    assert [path.name for path in record_file(repo).parent.iterdir()] == ["record.json"]


def test_creating_the_same_record_twice_is_a_conflict(repo, cli):
    cli("record", "create", stdin=AUTH)
    before = record_file(repo).read_text()
    code, reply = cli("record", "create", stdin=AUTH | {"name": "Another"})
    assert code == 1
    assert reply["error"] == "conflict"
    assert "record show auth" in reply["hint"]
    assert record_file(repo).read_text() == before


def test_a_parent_has_to_exist(repo, cli):
    child = {"name": "The CLI", "short_name": "cli", "types": ["code"], "parent": "blueprint"}
    code, reply = cli("record", "create", stdin=child)
    assert code == 1
    assert reply["error"] == "not_found"
    assert not record_file(repo, "cli").exists()

    cli("record", "create", stdin=SYSTEM)
    code, reply = cli("record", "create", stdin=child)
    assert code == 0, reply
    assert reply["record"]["parent"] == "blueprint"


def test_a_parent_has_to_be_a_system(repo, cli):
    cli("record", "create", stdin=AUTH)
    code, reply = cli(
        "record", "create", stdin={"name": "x", "short_name": "child", "types": ["code"], "parent": "auth"}
    )
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "parent:" in reply["message"]
    assert not record_file(repo, "child").exists()


def test_a_missing_record_is_not_found_and_the_hint_lists_the_ones_there(repo, cli):
    cli("record", "create", stdin=AUTH)
    code, reply = cli("record", "show", "billing")
    assert code == 1
    assert reply["error"] == "not_found"
    assert "auth" in reply["hint"]


@pytest.mark.parametrize(
    ("changes", "named"),
    [
        ({"status": "done"}, "status"),
        ({"next_number": {"D": 1, "C": 1}}, "next_number"),
        ({"next_number": {"D": 0, "C": 1, "R": 1}}, "next_number.D"),
        ({"schema_version": "one"}, "schema_version"),
        ({"schema_version": True}, "schema_version"),
        ({"next_number": {"D": True, "C": 1, "R": 1}}, "next_number.D"),
        ({"next_number": {"D": "3", "C": 1, "R": 1}}, "next_number.D"),
        ({"next_number": {"D": 1.5, "C": 1, "R": 1}}, "next_number.D"),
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


@pytest.mark.parametrize("text", ["{", "[]", "null", "5", ""])
def test_a_record_file_that_is_not_a_json_object_is_refused(repo, cli, text):
    cli("record", "create", stdin=AUTH)
    record_file(repo).write_text(text)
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


def test_a_counter_at_or_below_an_existing_unit_is_a_conflict(repo, cli):
    cli("record", "create", stdin=AUTH)
    add_unit(repo, "C001")
    code, reply = cli("record", "show", "auth")
    assert code == 1
    assert reply["error"] == "conflict"
    assert "next_number.C has to be 2" in reply["hint"]


def test_a_number_is_not_handed_out_twice(repo, cli):
    cli("record", "create", stdin=AUTH)
    taken = [store.take_number(repo, "auth", Kind.DECISION) for _ in range(3)]
    assert taken == [1, 2, 3]
    assert store.take_number(repo, "auth", Kind.CONSTRAINT) == 1

    _, shown = cli("record", "show", "auth")
    assert shown["record"]["next_number"] == {"D": 4, "C": 2, "R": 1}


def test_a_save_that_fails_hands_out_nothing(repo, cli, monkeypatch):
    cli("record", "create", stdin=AUTH)

    def fail(path: Path, data: object) -> None:
        raise OSError

    with monkeypatch.context() as patch:
        patch.setattr(repo_module, "write_json", fail)
        with pytest.raises(OSError):
            store.take_number(repo, "auth", Kind.DECISION)
    assert store.take_number(repo, "auth", Kind.DECISION) == 1


def test_processes_running_at_once_get_different_numbers(repo, cli):
    cli("record", "create", stdin=AUTH)
    take = (
        "import sys; from pathlib import Path; "
        "from blueprint.record import store; from blueprint.unit.model import Kind; "
        "print(*[store.take_number(Path(sys.argv[1]), 'auth', Kind.DECISION) for _ in range(5)])"
    )
    running = [
        subprocess.Popen([sys.executable, "-c", take, str(repo)], cwd=CLI, stdout=subprocess.PIPE, text=True)
        for _ in range(6)
    ]
    taken = [int(number) for process in running for number in process.communicate()[0].split()]
    assert sorted(taken) == list(range(1, 31))


def test_a_folder_named_like_a_record_file_is_no_record(repo, cli):
    record_file(repo).mkdir(parents=True)
    code, reply = cli("record", "show", "auth")
    assert (code, reply["error"]) == (1, "not_found")
    assert "none yet" in reply["hint"]
    code, reply = cli("record", "create", stdin=AUTH)
    assert (code, reply["error"]) == (1, "environment")
