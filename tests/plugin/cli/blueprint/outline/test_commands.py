import json

import pytest

from tests.plugin.cli.blueprint.support import AUTH, NO_DATA, RETRIES, add_unit, edit_record, outline_file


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
