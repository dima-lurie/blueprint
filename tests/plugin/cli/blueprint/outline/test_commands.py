import fcntl
import json
import os
import subprocess
import sys
import time

import pytest

from tests.plugin.cli.blueprint.support import (
    AUTH,
    CLI,
    NO_DATA,
    RETRIES,
    add_unit,
    edit_record,
    outline_file,
    parse_reply,
    unit_file,
)


@pytest.fixture
def auth(repo, cli) -> None:
    cli("record", "create", stdin=AUTH)


def test_revise_writes_the_whole_outline_and_returns_it_with_the_folder(repo, auth, cli):
    outline = {"declared_sections": [RETRIES], "not_applicable": [NO_DATA]}
    code, reply = cli("outline", "revise", "auth", stdin=outline)
    assert code == 0, reply
    assert reply["outline"] == outline
    assert reply["folder"] == str(repo / "blueprint" / "auth")
    assert json.loads(outline_file(repo).read_text()) == outline


def test_revise_replaces_the_outline_and_what_is_left_out_is_gone(repo, auth, cli):
    cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES], "not_applicable": [NO_DATA]})
    code, reply = cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    assert code == 0, reply
    assert json.loads(outline_file(repo).read_text()) == {"declared_sections": [RETRIES], "not_applicable": []}


def test_revising_twice_changes_nothing(repo, auth, cli):
    outline = {"declared_sections": [RETRIES], "not_applicable": [NO_DATA]}
    _, first = cli("outline", "revise", "auth", stdin=outline)
    written = outline_file(repo).read_text()
    code, second = cli("outline", "revise", "auth", stdin=outline)
    assert code == 0, second
    assert second == first
    assert outline_file(repo).read_text() == written


def test_the_outline_of_a_record_that_does_not_exist_is_not_found(repo, cli):
    code, reply = cli("outline", "revise", "billing", stdin={})
    assert (code, reply["error"]) == (1, "not_found")
    assert not (repo / "blueprint" / "billing").exists()


@pytest.mark.parametrize("name", ["../auth", "Auth", ".git", "a" * 41])
def test_a_malformed_record_name_is_refused(repo, cli, name):
    code, reply = cli("outline", "revise", name, stdin={})
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "short name" in reply["hint"]


def test_nothing_on_standard_input_is_refused(repo, auth, cli):
    code, reply = cli("outline", "revise", "auth", stdin="")
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "outline schema" in reply["hint"]


@pytest.mark.parametrize("argv", [["outline", "schema", "auth"], ["outline", "revise", "auth", "extra"]])
def test_an_extra_argument_is_refused(repo, auth, cli, argv):
    code, reply = cli(*argv, stdin={})
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "Unexpected argument" in reply["message"]
    assert not outline_file(repo).exists()


def placed(cli, title: str, **place: str) -> None:
    unit = {"title": title, "statement": "A statement.", "why": "A reason."} | place
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=unit)
    assert code == 0, reply


@pytest.mark.parametrize(
    ("mark", "held"),
    [
        (NO_DATA, "not_applicable.0: data has units D001"),
        ({"topic": "interface", "reason": "No caller."}, "not_applicable.0: interface has units D002, D003"),
        (
            {"topic": "interface", "section": "failure", "reason": "Nothing fails."},
            "not_applicable.0: interface / failure has units D003",
        ),
    ],
)
def test_a_mark_on_a_place_that_has_units_is_a_conflict(repo, auth, cli, mark, held):
    placed(cli, "one", topic="data")
    placed(cli, "two", topic="interface")
    placed(cli, "three", topic="interface", section="failure")
    code, reply = cli("outline", "revise", "auth", stdin={"not_applicable": [mark]})
    assert (code, reply["error"]) == (1, "conflict")
    assert held in reply["message"]
    assert "unit revise auth --unit" in reply["hint"]
    assert not outline_file(repo).exists()


def test_a_declared_section_that_has_units_cannot_be_left_out(repo, auth, cli):
    other = RETRIES | {"section": "timeouts", "description": "How long a call may take."}
    cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES, other]})
    placed(cli, "one", topic="interface", section="retries")
    placed(cli, "two", topic="interface", section="retries")
    written = outline_file(repo).read_text()
    code, reply = cli("outline", "revise", "auth", stdin={})
    assert (code, reply["error"]) == (1, "conflict")
    assert "declared_sections: interface / retries is left out, but units D001, D002 sit in it" in reply["message"]
    assert "timeouts" not in reply["message"]
    assert outline_file(repo).read_text() == written
    code, reply = cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    assert code == 0, reply


def test_while_the_old_outline_is_faulty_a_section_that_has_units_is_kept(repo, auth, cli):
    cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    placed(cli, "one", topic="interface", section="retries")
    outline_file(repo).write_text("{")
    code, reply = cli("outline", "revise", "auth", stdin={})
    assert (code, reply["error"]) == (1, "conflict")
    code, reply = cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    assert code == 0, reply


def test_a_unit_already_out_of_place_does_not_block_the_outline(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="interface", section="nowhere")
    code, reply = cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    assert code == 0, reply


def test_the_place_a_faulty_unit_file_names_still_counts(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="data", why="")
    code, reply = cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    assert (code, reply["error"]) == (1, "conflict")
    assert "data has units D001" in reply["message"]


def test_a_folder_where_the_outline_file_should_be_is_named_in_the_refusal(repo, auth, cli):
    outline_file(repo).mkdir()
    code, reply = cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    assert (code, reply["error"]) == (1, "environment")
    assert reply["message"].endswith(str(outline_file(repo)))
    assert outline_file(repo).is_dir()
    assert [path.name for path in outline_file(repo).parent.iterdir() if path.name.endswith(".tmp")] == []


def test_a_unit_already_in_a_marked_place_does_not_block_keeping_the_mark(repo, auth, cli):
    # As a merge of a branch that marked data with one that placed a unit there leaves it.
    cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="data")
    code, reply = cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    assert code == 0, reply
    code, reply = cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES], "not_applicable": [NO_DATA]})
    assert code == 0, reply


def test_a_mark_the_outline_adds_is_held_to_a_unit_already_there(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="data")
    code, reply = cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    assert (code, reply["error"]) == (1, "conflict")


def test_while_the_old_outline_is_faulty_a_unit_out_of_place_is_named_as_maybe_declared(repo, auth, cli):
    outline_file(repo).write_text("{")
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="interface", section="nowhere")
    code, reply = cli("outline", "revise", "auth", stdin={})
    assert (code, reply["error"]) == (1, "conflict")
    assert "units D001 sit in interface / nowhere, which this outline does not declare" in reply["message"]
    assert "outline.json it replaces cannot be read, so it may have declared it" in reply["message"]
    nowhere = RETRIES | {"section": "nowhere"}
    code, reply = cli("outline", "revise", "auth", stdin={"declared_sections": [nowhere]})
    assert code == 0, reply


@pytest.mark.parametrize(
    ("text", "outline"),
    [
        # A faulty file whose topic is none of the topics, with a section.
        (json.dumps({"id": "D001.01", "topic": "testing", "section": "x"}), {"not_applicable": [NO_DATA]}),
        # A sound unit under a topic the record's types do not require, with a section.
        (
            json.dumps({"id": "D001.01", "title": "t", "statement": "s", "why": "w", "topic": "flow", "section": "x"}),
            {},
        ),
        # A file that is not JSON: its place cannot be read.
        ("{", {"not_applicable": [NO_DATA]}),
    ],
)
def test_a_unit_whose_place_is_not_in_the_outline_does_not_block_it(repo, auth, cli, text, outline):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    unit_file(repo, "D001").write_text(text)
    code, reply = cli("outline", "revise", "auth", stdin=outline)
    assert code == 0, reply


def test_the_section_a_faulty_unit_file_names_still_counts(repo, auth, cli):
    cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="interface", section="retries", why="")
    code, reply = cli("outline", "revise", "auth", stdin={})
    assert (code, reply["error"]) == (1, "conflict")
    assert "interface / retries is left out, but units D001 sit in it" in reply["message"]


RUN = """
import io, sys
from blueprint.cli.main import main
sys.stdin = io.StringIO(sys.argv[1])
main(sys.argv[2:])
"""


IN_DATA = json.dumps({"title": "t", "statement": "s", "why": "w", "topic": "data"})


def unit_place(repo) -> str | None:
    return json.loads(unit_file(repo, "D001").read_text()).get("topic") if unit_file(repo, "D001").exists() else None


@pytest.mark.parametrize(
    "unit_call", [("unit", "create", "auth", "--kind", "D"), ("unit", "revise", "auth", "--unit", "D001")]
)
def test_a_unit_and_a_mark_written_at_once_wait_for_the_lock_and_one_of_them_is_refused(repo, auth, cli, unit_call):
    if unit_call[1] == "revise":
        cli("unit", "create", "auth", "--kind", "D", stdin={"title": "t", "statement": "s", "why": "w"})
    folder = repo / "blueprint" / "auth"
    env = os.environ | {"PYTHONPATH": str(CLI)}
    calls = [(IN_DATA, *unit_call), (json.dumps({"not_applicable": [NO_DATA]}), "outline", "revise", "auth")]
    handle = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        running = [
            subprocess.Popen([sys.executable, "-c", RUN, *call], cwd=repo, env=env, stdout=subprocess.PIPE, text=True)
            for call in calls
        ]
        time.sleep(1)
        # Both wait while the lock is held: neither has written.
        assert [process.poll() for process in running] == [None, None]
        assert unit_place(repo) is None
        assert not outline_file(repo).exists()
    finally:
        os.close(handle)
    replies = [parse_reply(process.communicate()[0]) for process in running]
    assert sorted(reply["ok"] for reply in replies) == [False, True], replies
    assert (unit_place(repo) == "data") != outline_file(repo).exists()
