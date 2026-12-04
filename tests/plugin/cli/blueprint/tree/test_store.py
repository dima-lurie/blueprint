import shutil
from pathlib import Path

import pytest

from tests.plugin.cli.blueprint.support import AUTH, SYSTEM, UNIT

# Each command that takes a record, as it is called on the record named auth.
COMMANDS = {
    "record show": (("record", "show", "auth"), None),
    "record validate": (("record", "validate", "auth"), None),
    "unit create": (("unit", "create", "auth", "--kind", "D"), UNIT | {"title": "Another"}),
    "unit revise": (("unit", "revise", "auth", "--unit", "D001"), UNIT | {"title": "Revised"}),
    "outline revise": (("outline", "revise", "auth"), {}),
}


@pytest.fixture
def nested(repo, cli) -> Path:
    # Moved by hand, as `git mv` would: no command places a record under another yet.
    cli("record", "create", stdin=SYSTEM)
    cli("record", "create", stdin=AUTH)
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    folder = repo / "blueprint" / "blueprint" / "auth"
    (repo / "blueprint" / "auth").rename(folder)
    return folder


@pytest.fixture
def twice(repo, cli) -> list[Path]:
    cli("record", "create", stdin=SYSTEM)
    cli("record", "create", stdin=AUTH)
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    copy = repo / "blueprint" / "blueprint" / "auth"
    shutil.copytree(repo / "blueprint" / "auth", copy)
    return [repo / "blueprint" / "auth", copy]


@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_finds_a_record_nested_in_another_records_folder(nested, cli, command):
    argv, stdin = COMMANDS[command]
    code, reply = cli(*argv, stdin=stdin)
    assert code == 0, reply
    assert reply["status"] == "ok", reply
    if "folder" in reply:
        assert reply["folder"] == str(nested)


def test_validate_without_a_name_checks_a_nested_record(nested, cli):
    (nested / "D001.json").write_text("not json")
    code, reply = cli("record", "validate")
    assert code == 0, reply
    assert reply["checked"] == 2
    assert list(reply["invalid"]) == ["auth"]


@pytest.mark.parametrize("command", COMMANDS)
def test_a_name_two_records_hold_refuses_the_command(twice, cli, command):
    argv, stdin = COMMANDS[command]
    code, reply = cli(*argv, stdin=stdin)
    assert code == 1
    assert reply["error"] == "conflict"
    for folder in twice:
        assert str(folder) in reply["message"]
    assert "renamed" in reply["hint"]


def test_validate_without_a_name_checks_both_records_of_a_duplicated_name(twice, cli):
    (twice[1] / "D001.json").write_text("not json")
    code, reply = cli("record", "validate")
    assert code == 0, reply
    assert reply["checked"] == 3
    assert reply["invalid"] == {"auth": {"issues": 1, "kinds": {"unit_file": 1}}}


def test_create_refuses_a_name_a_nested_record_holds(nested, cli):
    code, reply = cli("record", "create", stdin=AUTH)
    assert code == 1
    assert reply["error"] == "conflict"
    assert str(nested) in reply["message"]


def test_an_unknown_name_lists_the_records_of_the_whole_tree(nested, cli):
    code, reply = cli("record", "show", "billing")
    assert code == 1
    assert reply["error"] == "not_found"
    assert "auth, blueprint" in reply["hint"]


def test_the_walk_skips_symlinked_and_dot_folders(nested, repo, cli):
    # A link back up the tree would otherwise be walked forever, and a dot-folder is never a record.
    shutil.copytree(nested, repo / "blueprint" / ".auth")
    (nested / "loop").symlink_to(repo / "blueprint", target_is_directory=True)
    code, reply = cli("record", "validate")
    assert code == 0, reply
    assert reply["checked"] == 2
    code, reply = cli("record", "show", "auth")
    assert code == 0, reply
