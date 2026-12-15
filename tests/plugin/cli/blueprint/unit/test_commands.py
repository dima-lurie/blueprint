import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from blueprint.shared import repo as repo_module
from blueprint.unit import store as unit_store
from blueprint.unit.model import UNIT_NUMBER_SHAPE, Kind, UnitFile
from tests.plugin.cli.blueprint.support import (
    AUTH,
    CLI,
    NO_DATA,
    PLANNED_LINKS,
    RETRIES,
    SYSTEM,
    UNIT,
    add_unit,
    commit_all,
    edit_record,
    links_file,
    lock_is_held,
    outline_file,
    parse_reply,
    record_file,
    unit_file,
)


@pytest.fixture
def auth(repo, cli) -> Path:
    cli("tree", "init", stdin=AUTH)
    return repo / "blueprint" / "auth"


def counters(repo: Path) -> dict[str, int]:
    return json.loads(record_file(repo).read_text())["next_number"]


def titled(title: str, **fields: object) -> dict[str, object]:
    return UNIT | {"title": title} | fields


def test_a_created_unit_is_returned_with_its_id_and_the_records_folder(auth, cli):
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    assert code == 0, reply
    assert reply["unit"] == {"id": "D001.01"} | UNIT
    assert reply["folder"] == str(auth)

    _, shown = cli("record", "show", "auth")
    assert shown["units"] == {"D001": reply["unit"]}


def test_two_units_of_one_kind_get_different_numbers_and_each_kind_counts_alone(repo, auth, cli):
    made = [("D", "one"), ("D", "two"), ("C", "three"), ("R", "four"), ("D", "five")]
    ids = [cli("unit", "create", "auth", "--kind", kind, stdin=titled(title))[1]["unit"]["id"] for kind, title in made]
    assert ids == ["D001.01", "D002.01", "C001.01", "R001.01", "D003.01"]
    assert counters(repo) == {"D": 4, "C": 2, "R": 2}


def test_the_number_of_a_deleted_unit_is_not_handed_out_again(auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("one"))
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("two"))
    (auth / "D002.json").unlink()
    _, reply = cli("unit", "create", "auth", "--kind", "D", stdin=titled("two"))
    assert reply["unit"]["id"] == "D003.01"


@pytest.mark.parametrize(
    "unit",
    [titled("one", why="Another reason."), titled("x" * 89), titled("new", of="D007"), titled("new", of="D1")],
)
def test_a_refused_create_writes_nothing_and_uses_up_no_number(repo, auth, cli, unit):
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("one"))
    before = counters(repo)
    code, _ = cli("unit", "create", "auth", "--kind", "D", stdin=unit)
    assert code == 1
    assert counters(repo) == before
    assert sorted(path.name for path in auth.iterdir()) == [".links", "D001.json", "record.json"]
    assert [path.name for path in (auth / ".links").iterdir()] == ["D001.links.json"]
    _, reply = cli("unit", "create", "auth", "--kind", "D", stdin=titled("two"))
    assert reply["unit"]["id"] == "D002.01"


def test_a_repeated_create_returns_the_unit_and_writes_nothing(repo, auth, cli):
    _, first = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | {"topic": "purpose"})
    before = {path: path.read_bytes() for path in auth.rglob("*") if path.is_file()}
    code, second = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | {"topic": "purpose"})
    assert code == 0, second
    assert second == first
    assert {path: path.read_bytes() for path in auth.rglob("*") if path.is_file()} == before


def test_a_repeated_create_writes_the_links_file_its_unit_lacks(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 2, "R": 2})
    for unit in ("D001", "C001", "R001"):
        add_unit(repo, unit)
    for unit in ("D001", "C001"):
        links_file(repo, unit).unlink()
    for unit in ("D001", "C001", "R001"):
        fields = {"title": f"unit {unit}", "statement": "A statement.", "why": "A reason."}
        code, reply = cli("unit", "create", "auth", "--kind", unit[0], stdin=fields)
        assert code == 0, reply
        assert reply["unit"]["id"] == f"{unit}.01"
    assert json.loads(links_file(repo, "D001").read_text()) == PLANNED_LINKS
    assert sorted(path.name for path in links_file(repo, "D001").parent.iterdir()) == [
        "C001.links.json",
        "D001.links.json",
    ]
    assert counters(repo) == {"D": 2, "C": 2, "R": 2}
    _, validated = cli("record", "validate", "auth")
    assert [issue for issue in validated["issues"] if issue["kind"] == "links"] == []


def test_a_repeat_of_a_system_unit_writes_no_links_file(repo, cli):
    cli("tree", "init", stdin=SYSTEM)
    cli("unit", "create", "blueprint", "--kind", "D", stdin=UNIT)
    code, reply = cli("unit", "create", "blueprint", "--kind", "D", stdin=UNIT)
    assert (code, reply["unit"]["id"]) == (0, "D001.01")
    assert list(repo.rglob(".links")) == []


def test_a_unit_of_another_kind_with_the_same_fields_is_no_repeat(repo, auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    code, reply = cli("unit", "create", "auth", "--kind", "C", stdin=UNIT)
    assert (code, reply["unit"]["id"]) == (0, "C001.01")


def test_the_same_title_with_another_text_is_a_conflict_that_names_the_unit(repo, auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | {"statement": "Another statement."})
    assert code == 1
    assert reply["error"] == "conflict"
    assert "D001" in reply["message"]
    assert str(auth) in reply["message"]
    assert "unit revise auth --unit D001" in reply["hint"]
    assert not unit_file(repo, "D002").exists()


def test_another_unit_with_the_same_title_is_a_conflict_even_if_the_rest_differs(auth, cli):
    cli("unit", "create", "auth", "--kind", "C", stdin=UNIT)
    code, reply = cli("unit", "create", "auth", "--kind", "C", stdin=UNIT | {"why": "Another reason."})
    assert (code, reply["error"]) == (1, "conflict")
    assert "C001" in reply["message"]


def test_units_of_different_kinds_may_share_a_title(auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    code, reply = cli("unit", "create", "auth", "--kind", "R", stdin=UNIT)
    assert code == 0, reply


@pytest.mark.parametrize("flags", [[], ["--kind", "X"], ["--kind", "d"], ["--kind", "decision"], ["--kind", ""]])
def test_a_missing_or_unknown_kind_is_refused_with_the_three_letters_and_their_meaning(auth, cli, flags):
    code, reply = cli("unit", "create", "auth", *flags, stdin=UNIT)
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert Kind.described() in reply["hint"]


def test_of_names_a_unit_that_is_in_the_record(auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("one"))
    code, reply = cli("unit", "create", "auth", "--kind", "R", stdin=titled("two", of="D002"))
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert f"of: {auth} has no unit D002" in reply["message"]
    assert "D001" in reply["hint"]

    code, reply = cli("unit", "create", "auth", "--kind", "R", stdin=titled("two", of="D001"))
    assert code == 0, reply
    assert reply["unit"]["of"] == "D001"


def test_revise_overwrites_the_unit_and_keeps_its_id(repo, auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("one"))
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("two", of="D001"))
    before = counters(repo)
    changed = {"title": "two, reworded", "statement": "Another statement.", "why": "Another reason."}
    code, reply = cli("unit", "revise", "auth", "--unit", "D002", stdin=changed)
    assert code == 0, reply
    assert reply["unit"] == {"id": "D002.01"} | changed
    assert reply["folder"] == str(auth)
    assert json.loads(unit_file(repo, "D002").read_text()) == {"id": "D002.01"} | changed
    assert counters(repo) == before


def test_revising_twice_changes_nothing(repo, auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    changed = UNIT | {"why": "Another reason."}
    _, first = cli("unit", "revise", "auth", "--unit", "D001", stdin=changed)
    written = unit_file(repo, "D001").read_text()
    code, second = cli("unit", "revise", "auth", "--unit", "D001", stdin=changed)
    assert code == 0, second
    assert second == first
    assert unit_file(repo, "D001").read_text() == written


def test_revise_refuses_a_title_another_unit_of_its_kind_has(repo, auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("one"))
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("two"))
    written = unit_file(repo, "D002").read_text()
    code, reply = cli("unit", "revise", "auth", "--unit", "D002", stdin=titled("one"))
    assert (code, reply["error"]) == (1, "conflict")
    assert "D001" in reply["message"]
    assert unit_file(repo, "D002").read_text() == written


def test_a_unit_cannot_belong_to_itself(auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT | {"of": "D001"})
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "of: D001 cannot belong to itself" in reply["message"]


def test_revise_checks_of_like_create(auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT | {"of": "C001"})
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "has no unit C001" in reply["message"]


def test_revising_a_unit_that_is_not_there_names_the_ones_that_are(auth, cli):
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT)
    assert (code, reply["error"]) == (1, "not_found")
    assert "none yet" in reply["hint"]

    cli("unit", "create", "auth", "--kind", "C", stdin=UNIT)
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT)
    assert (code, reply["error"]) == (1, "not_found")
    assert "D001" in reply["message"]
    assert str(auth) in reply["message"]
    assert "C001" in reply["hint"]


@pytest.mark.parametrize("flags", [[], ["--unit", "D1"], ["--unit", "D001.01"], ["--unit", "../record"]])
def test_a_missing_or_malformed_unit_number_is_refused(auth, cli, flags):
    code, reply = cli("unit", "revise", "auth", *flags, stdin=UNIT)
    assert code == 1
    assert reply["error"] == "invalid_input"
    if flags:
        assert reply["hint"] == f"A unit number is {UNIT_NUMBER_SHAPE}."


@pytest.mark.parametrize("verb", ["create", "revise"])
@pytest.mark.parametrize("name", ["../auth", "Auth", "a/b", ".git", "a" * 41])
def test_a_malformed_record_name_is_refused(repo, cli, verb, name):
    flag = ["--kind", "D"] if verb == "create" else ["--unit", "D001"]
    code, reply = cli("unit", verb, name, *flag, stdin=UNIT)
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "short name" in reply["hint"]


@pytest.mark.parametrize("verb", ["create", "revise"])
def test_a_unit_of_a_record_that_does_not_exist_is_not_found(repo, cli, verb):
    flag = ["--kind", "D"] if verb == "create" else ["--unit", "D001"]
    code, reply = cli("unit", verb, "billing", *flag, stdin=UNIT)
    assert (code, reply["error"]) == (1, "not_found")
    assert not (repo / "blueprint" / "billing").exists()


@pytest.mark.parametrize(
    "argv",
    [
        ["unit", "schema", "auth"],
        ["unit", "create", "auth", "--kind", "D", "extra"],
        ["unit", "revise", "auth", "--unit", "D001", "extra"],
    ],
)
def test_an_extra_argument_is_refused(auth, cli, argv):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    code, reply = cli(*argv, stdin=titled("other"))
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "Unexpected argument" in reply["message"]


def test_a_faulty_unit_file_does_not_block_a_write_and_is_named_in_its_reply(repo, auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    unit_file(repo, "D001").write_text("{")
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=titled("other"))
    # Partial on a write means written: a write that did not happen is always failed.
    assert (code, reply["status"]) == (0, "partial")
    assert reply["unit"]["id"] == "D002.01"
    assert unit_file(repo, "D002").exists()
    assert list(reply["faulty"]) == ["D001"]
    assert "content" not in reply["faulty"]["D001"]
    assert reply["hint"].startswith("D002 was created. ")


def test_revise_repairs_each_of_several_faulty_units_and_keeps_its_id(repo, auth, cli):
    edit_record(repo, next_number={"D": 3, "C": 1, "R": 1})
    add_unit(repo, "D001", id="D001.04", title="x" * 100)
    add_unit(repo, "D002", why="")
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=titled("short"))
    assert (code, reply["status"]) == (0, "partial")
    assert reply["unit"]["id"] == "D001.04"
    assert list(reply["faulty"]) == ["D002"]
    assert reply["hint"].startswith("D001 was revised. ")
    # The repair of the last faulty file answers ok: nothing is faulty after it.
    code, reply = cli("unit", "revise", "auth", "--unit", "D002", stdin=titled("also short"))
    assert (code, reply["status"]) == (0, "ok")
    assert "faulty" not in reply
    _, shown = cli("record", "show", "auth")
    assert list(shown["units"]) == ["D001", "D002"]
    assert "faulty" not in shown


@pytest.mark.parametrize("text", ["{", "[]", json.dumps(UNIT), json.dumps({"id": "D002.01"} | UNIT)])
def test_a_faulty_unit_whose_id_cannot_be_read_is_not_revised(repo, auth, cli, text):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    unit_file(repo, "D001").write_text(text)
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT)
    assert (code, reply["error"]) == (1, "invalid_input")
    assert str(unit_file(repo, "D001")) in reply["message"]
    assert "by hand" in reply["hint"]
    assert unit_file(repo, "D001").read_text() == text


def test_the_title_and_presence_of_a_faulty_unit_still_count(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", title="taken", why="")
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=titled("taken"))
    assert (code, reply["error"]) == (1, "conflict")
    code, reply = cli("unit", "create", "auth", "--kind", "C", stdin=titled("new", of="D001"))
    assert code == 0, reply


def test_a_save_that_fails_hands_out_nothing(repo, auth, cli, monkeypatch):
    def fail(path: Path, data: object) -> None:
        raise OSError(13, "Permission denied", str(path))

    with monkeypatch.context() as patch:
        patch.setattr(repo_module, "write_json", fail)
        code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    assert (code, reply["error"]) == (1, "environment")
    _, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    assert reply["unit"]["id"] == "D001.01"


def test_a_unit_whose_file_cannot_be_written_never_shares_its_number(repo, auth, cli, monkeypatch):
    write = repo_module.write_json

    def fail_for_units(path: Path, data: object) -> None:
        if path.name != "record.json":
            raise OSError(13, "Permission denied", str(path))
        write(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(repo_module, "write_json", fail_for_units)
        code, _ = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    assert code == 1
    _, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    assert reply["unit"]["id"] == "D002.01"


CREATE_FIVE = """
import io, json, sys
from blueprint.cli.main import main
for n in range(5):
    sys.stdin = io.StringIO(json.dumps({"title": f"{sys.argv[1]}-{n}", "statement": "s", "why": "w"}))
    main(["unit", "create", "auth", "--kind", "D"])
"""


def test_processes_creating_units_at_once_get_different_numbers(repo, auth):
    env = os.environ | {"PYTHONPATH": str(CLI)}
    running = [
        subprocess.Popen(
            [sys.executable, "-c", CREATE_FIVE, str(p)], cwd=repo, env=env, stdout=subprocess.PIPE, text=True
        )
        for p in range(6)
    ]
    out = [process.communicate()[0] for process in running]
    replies = [parse_reply(line) for text in out for line in text.splitlines(keepends=True)]
    assert all(reply["status"] == "ok" for reply in replies), replies
    assert sorted(reply["unit"]["id"] for reply in replies) == [f"D{n:03}.01" for n in range(1, 31)]
    assert counters(repo)["D"] == 31


def test_hand_added_units_count_for_of_and_titles(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001")
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=titled("unit D001"))
    assert (code, reply["error"]) == (1, "conflict")
    code, reply = cli("unit", "create", "auth", "--kind", "C", stdin=titled("new", of="D001"))
    assert code == 0, reply


def test_the_edges_of_a_text_are_trimmed_before_it_is_counted_compared_and_stored(repo, auth, cli):
    padded = {"title": "  Use passwords \n", "statement": "\tA statement.  ", "why": " " * 40 + "y" * 330 + " " * 40}
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=padded)
    assert code == 0, reply
    assert reply["unit"] == {"id": "D001.01", "title": "Use passwords", "statement": "A statement.", "why": "y" * 330}
    assert json.loads(unit_file(repo, "D001").read_text()) == reply["unit"]
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=titled("Use passwords "))
    assert (code, reply["error"]) == (1, "conflict")
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=titled("   "))
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "title:" in reply["message"]


def test_the_schema_says_nothing_about_trimming(cli):
    _, reply = cli("unit", "schema")
    assert "trim" not in json.dumps(reply).lower()
    assert "strip" not in json.dumps(reply).lower()


def test_a_unit_is_placed_under_a_topic_and_a_section_and_the_place_is_stored(repo, auth, cli):
    place = {"topic": "interface", "section": "failure"}
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | place)
    assert code == 0, reply
    assert reply["unit"] == {"id": "D001.01"} | UNIT | place
    assert json.loads(unit_file(repo, "D001").read_text()) == reply["unit"]
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=titled("topic alone", topic="purpose"))
    assert code == 0, reply
    assert "section" not in json.loads(unit_file(repo, "D002").read_text())


@pytest.mark.parametrize(
    ("place", "problem"),
    [
        ({"topic": "flow"}, "the record's types do not require the topic flow"),
        ({"topic": "interface", "section": "trigger"}, "the topic interface has no section trigger"),
        ({"topic": "scope", "section": "failure"}, "the topic scope has no section failure"),
        ({"topic": "interface", "section": "Failure"}, "the topic interface has no section Failure"),
    ],
)
@pytest.mark.parametrize("verb", ["create", "revise"])
def test_a_place_the_record_does_not_allow_is_refused_with_the_places_it_allows(repo, auth, cli, place, problem, verb):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    written = unit_file(repo, "D001").read_text()
    flags = ["--kind", "D"] if verb == "create" else ["--unit", "D001"]
    code, reply = cli("unit", verb, "auth", *flags, stdin=titled("placed") | place)
    assert (code, reply["error"]) == (1, "invalid_input")
    assert f"Its place: {problem}." in reply["message"]
    assert "The places auth allows: purpose, scope, interface, interface / failure, data." in reply["hint"]
    assert "outline revise auth" in reply["hint"]
    assert unit_file(repo, "D001").read_text() == written
    assert not unit_file(repo, "D002").exists()


def test_a_section_the_record_declares_is_a_place(repo, auth, cli):
    retries = {"topic": "interface", "section": "retries"}
    code, _ = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | retries)
    assert code == 1
    cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | retries)
    assert code == 0, reply
    assert reply["unit"]["section"] == "retries"


@pytest.mark.parametrize(
    ("mark", "place"),
    [
        (NO_DATA, {"topic": "data"}),
        ({"topic": "interface", "reason": "No caller."}, {"topic": "interface", "section": "failure"}),
        (
            {"topic": "interface", "section": "failure", "reason": "Nothing fails."},
            {"topic": "interface", "section": "failure"},
        ),
    ],
)
def test_a_place_marked_not_applicable_takes_no_unit(repo, auth, cli, mark, place):
    cli("outline", "revise", "auth", stdin={"not_applicable": [mark]})
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | place)
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "is marked not applicable" in reply["message"]
    marked = f"{mark['topic']} / {mark['section']}" if "section" in mark else mark["topic"]
    allowed = reply["hint"].split("allows: ", 1)[1].split(". ", 1)[0].split(", ")
    assert marked not in allowed
    assert "purpose" in allowed


def test_while_the_outline_is_faulty_only_the_places_of_the_types_count(repo, auth, cli):
    cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    outline_file(repo).write_text("{")
    code, reply = cli(
        "unit", "create", "auth", "--kind", "D", stdin=UNIT | {"topic": "interface", "section": "retries"}
    )
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "outline.json is faulty" in reply["hint"]
    assert "outline revise auth" in reply["hint"]
    code, reply = cli(
        "unit", "create", "auth", "--kind", "D", stdin=UNIT | {"topic": "interface", "section": "failure"}
    )
    assert code == 0, reply


def test_revise_moves_a_unit_to_another_place_and_takes_its_place_away(repo, auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | {"topic": "data"})
    failure = {"topic": "interface", "section": "failure"}
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT | failure)
    assert code == 0, reply
    assert json.loads(unit_file(repo, "D001").read_text()) == {"id": "D001.01"} | UNIT | failure
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT)
    assert code == 0, reply
    assert json.loads(unit_file(repo, "D001").read_text()) == {"id": "D001.01"} | UNIT


def test_a_unit_moved_away_lets_the_outline_mark_its_old_place(repo, auth, cli):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | {"topic": "data"})
    code, reply = cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    assert (code, reply["error"]) == (1, "conflict")
    assert "unit revise auth --unit" in reply["hint"]
    cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT | {"topic": "purpose"})
    code, reply = cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    assert code == 0, reply


def test_a_unit_refused_for_its_place_uses_up_no_number(repo, auth, cli):
    before = counters(repo)
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | {"topic": "flow"})
    assert (code, reply["error"]) == (1, "invalid_input")
    assert counters(repo) == before


@pytest.mark.parametrize("verb", ["create", "revise"])
def test_a_unit_is_written_under_the_record_folders_lock(repo, auth, cli, monkeypatch, verb):
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    seen: list[bool] = []
    write = unit_store.write_unit

    def probed(folder: Path, unit: UnitFile) -> None:
        seen.append(lock_is_held(folder))
        write(folder, unit)

    monkeypatch.setattr(unit_store, "write_unit", probed)
    flags = ["--kind", "D"] if verb == "create" else ["--unit", "D001"]
    code, reply = cli("unit", verb, "auth", *flags, stdin=titled("placed", topic="data"))
    assert code == 0, reply
    assert seen == [True]


@pytest.mark.parametrize("place", [{}, {"topic": "purpose"}])
def test_a_write_while_the_outline_is_faulty_is_partial_whether_the_unit_is_placed_or_not(repo, auth, cli, place):
    outline_file(repo).write_text("{")
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | place)
    assert (code, reply["status"]) == (0, "partial")
    assert unit_file(repo, "D001").exists()
    # What the outline's file holds comes with `record show`, not with every write.
    assert reply["faulty_outline"] == {"problems": reply["faulty_outline"]["problems"]}
    assert "faulty" not in reply
    assert reply["hint"].startswith("D001 was created. ")
    assert "`blueprint outline revise auth`" in reply["hint"]
    # The reason given is the one true of a write, which returns nothing that is missing or misplaced.
    assert "a unit placed in a section it declares is refused until then" in reply["hint"]
    assert "missing or misplaced" not in reply["hint"]
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=titled("other") | place)
    assert (code, reply["status"]) == (0, "partial")
    assert reply["hint"].startswith("D001 was revised. ")


def test_the_hint_of_a_partial_reply_is_in_the_order_of_repair(repo, auth, cli):
    edit_record(repo, next_number={"D": 3, "C": 1, "R": 1})
    add_unit(repo, "D001", title="x" * 100)
    unit_file(repo, "D002").write_text("{")
    outline_file(repo).write_text("{")
    _, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    hint = reply["hint"]
    # A faulty outline refuses a unit placed in a section it declares, so it is repaired before the units.
    order = [hint.index(part) for part in ("D003 was created.", "outline.json is faulty", "`revise`:", "`by_hand`:")]
    assert order == sorted(order)
    assert set(reply) == {"status", "unit", "folder", "faulty_outline", "faulty", "hint", "next"}


def test_revise_that_repairs_the_only_faulty_unit_over_a_faulty_outline_names_only_the_outline(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", title="x" * 100)
    outline_file(repo).write_text("{")
    code, reply = cli("unit", "revise", "auth", "--unit", "D001", stdin=titled("short"))
    assert (code, reply["status"]) == (0, "partial")
    assert "faulty" not in reply
    assert list(reply["faulty_outline"]) == ["problems"]
    assert "A unit in `faulty`" not in reply["hint"]


def test_a_created_decision_or_constraint_of_a_component_gets_a_planned_links_file_and_a_rejection_none(auth, cli):
    for kind in "DCR":
        cli("unit", "create", "auth", "--kind", kind, stdin=titled(kind))
    assert sorted(path.name for path in (auth / ".links").iterdir()) == ["C001.links.json", "D001.links.json"]
    assert json.loads((auth / ".links" / "D001.links.json").read_text()) == PLANNED_LINKS
    _, reply = cli("record", "validate", "auth")
    assert [issue for issue in reply["issues"] if issue["kind"] == "links"] == []


def test_the_units_of_a_system_get_no_links_file(repo, cli):
    cli("tree", "init", stdin=SYSTEM)
    for kind in "DC":
        cli("unit", "create", "blueprint", "--kind", kind, stdin=titled(kind))
    assert (repo / "blueprint" / "blueprint" / "D001.json").is_file()
    assert list(repo.rglob(".links")) == []


def test_a_links_folder_that_cannot_be_made_fails_the_create_before_anything_is_written(repo, auth, cli):
    (auth / ".links").write_text("")
    before = {path: path.read_bytes() for path in auth.rglob("*") if path.is_file()}
    code, reply = cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    assert (code, reply["error"]) == (1, "environment")
    assert ".links" in reply["message"]
    assert {path: path.read_bytes() for path in auth.rglob("*") if path.is_file()} == before
    code, reply = cli("unit", "create", "auth", "--kind", "R", stdin=UNIT)
    assert (code, reply["unit"]["id"]) == (0, "R001.01")


@pytest.fixture
def three(repo, auth, cli) -> Path:
    # auth (a code record at the top) with D001, D002 belonging to D001, and R001 rejected for D001; committed.
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    cli("unit", "create", "auth", "--kind", "D", stdin=titled("Hash them", of="D001"))
    cli("unit", "create", "auth", "--kind", "R", stdin=titled("Plain text", of="D001"))
    commit_all(repo)
    return repo / "blueprint" / "auth"


def test_remove_deletes_several_units_with_their_links_files_and_keeps_the_numbers(three, repo, cli):
    code, reply = cli("unit", "remove", "auth", "--unit", "D002", "--unit", "R001", "--unit", "D002")
    assert code == 0, reply
    assert reply["removed"] == ["D002", "R001"]
    assert reply["folder"] == str(three)
    assert sorted(path.name for path in three.glob("*.json")) == ["D001.json", "record.json"]
    assert not links_file(repo, "D002").exists()
    assert links_file(repo, "D001").is_file()
    assert [path.name for path in (repo / "blueprint").iterdir()] == ["auth"]
    assert counters(repo) == {"D": 3, "C": 1, "R": 2}

    code, again = cli("unit", "remove", "auth", "--unit", "D002")
    assert code == 1
    assert again["error"] == "not_found"
    _, valid = cli("record", "validate", "auth")
    assert valid["valid"], valid


def test_remove_refuses_a_unit_another_belongs_to_unless_both_go(three, cli):
    code, reply = cli("unit", "remove", "auth", "--unit", "D001", "--unit", "D002")
    assert code == 1
    assert reply["error"] == "not_allowed_now"
    assert "R001 belongs to D001" in reply["message"]
    assert "D002 belongs" not in reply["message"]
    assert (three / "D001.json").is_file()
    assert (three / "D002.json").is_file()

    code, reply = cli("unit", "remove", "auth", "--unit", "D001", "--unit", "D002", "--unit", "R001")
    assert code == 0, reply


def test_remove_refuses_a_unit_a_faulty_file_belongs_to(three, cli):
    (three / "C001.json").write_text(json.dumps({"id": "C001.01", "of": "D002"}))
    code, reply = cli("unit", "remove", "auth", "--unit", "D002")
    assert code == 1
    assert "C001 belongs to D002" in reply["message"]


@pytest.mark.parametrize("where", ["D001.json", ".links/D001.links.json"])
def test_remove_refuses_a_unit_named_elsewhere(three, repo, cli, where):
    path = three / where
    data = json.loads(path.read_text())
    if where.startswith(".links"):
        data |= {"state": "implemented", "revision": 1, "references": {"auth:R001": "R001.01"}}
    else:
        data["statement"] = "As [[R001]] says, and [[D002]] is gone with it."
    path.write_text(json.dumps(data))
    commit_all(repo)

    code, reply = cli("unit", "remove", "auth", "--unit", "R001")
    assert code == 1
    assert reply["error"] == "not_allowed_now"
    assert f"auth/{where} names auth:R001" in reply["message"]
    assert ("no command changes it" in reply["hint"]) == where.startswith(".links")


def test_a_reference_from_a_unit_removed_with_it_does_not_count(three, repo, cli):
    path = three / "D002.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"statement": "Unlike [[R001]]."}))
    commit_all(repo)
    code, reply = cli("unit", "remove", "auth", "--unit", "D002", "--unit", "R001")
    assert code == 0, reply


@pytest.mark.parametrize("change", ["untracked", "modified"])
def test_remove_refuses_units_git_does_not_hold(three, repo, cli, change):
    if change == "untracked":
        cli("unit", "create", "auth", "--kind", "C", stdin=titled("New"))
        number = "C001"
    else:
        (three / "R001.json").write_text(json.dumps({"id": "R001.01"}))
        number = "R001"
    code, reply = cli("unit", "remove", "auth", "--unit", number)
    assert code == 1
    assert reply["error"] == "not_allowed_now"
    assert f"{number}.json" in reply["message"]
    assert (three / f"{number}.json").is_file()


def test_remove_holds_the_records_lock(three, cli, monkeypatch):
    held = []
    monkeypatch.setattr("blueprint.shared.repo.discard", lambda root, paths: held.append(lock_is_held(three)))
    assert cli("unit", "remove", "auth", "--unit", "R001")[0] == 0
    assert held == [True]


@pytest.mark.parametrize("argv", [[], ["auth"], ["auth", "--unit", "D1"], ["auth", "D001"]])
def test_remove_needs_a_record_and_well_formed_units(repo, auth, cli, argv):
    code, reply = cli("unit", "remove", *argv)
    assert code == 1
    assert reply["error"] == "invalid_input"


def test_remove_refuses_a_unit_another_record_names(three, repo, cli):
    edit_record(repo, types=["system", "code"])
    cli("record", "create", "--under", "auth", stdin=AUTH | {"name": "Billing", "short_name": "billing"})
    cli("unit", "create", "billing", "--kind", "D", stdin=titled("Bill", statement="Signs in as [[auth:R001]] says."))
    commit_all(repo)
    code, reply = cli("unit", "remove", "auth", "--unit", "R001")
    assert code == 1
    assert reply["error"] == "not_allowed_now"
    assert "billing/D001.json names auth:R001" in reply["message"]


def test_remove_refuses_a_links_file_git_does_not_hold(three, repo, cli):
    links_file(repo, "D002").write_text(json.dumps(PLANNED_LINKS | {"revision": None}) + " ")
    code, reply = cli("unit", "remove", "auth", "--unit", "D002")
    assert code == 1
    assert reply["error"] == "not_allowed_now"
    assert "D002.links.json" in reply["message"]


def test_one_missing_unit_removes_none(three, cli):
    code, reply = cli("unit", "remove", "auth", "--unit", "R001", "--unit", "D009")
    assert code == 1
    assert reply["error"] == "not_found"
    assert "D009" in reply["message"]
    assert (three / "R001.json").is_file()


@pytest.fixture
def billing(three, repo, cli) -> Path:
    # billing, a component beneath auth, whose D001 is one a link may name.
    edit_record(repo, types=["system", "code"])
    cli("record", "create", "--under", "auth", stdin=AUTH | {"name": "Billing", "short_name": "billing"})
    cli("unit", "create", "billing", "--kind", "D", stdin=titled("Bill"))
    return repo / "blueprint" / "auth" / "billing"


def test_a_link_to_a_unit_of_the_record_or_of_another_is_written_as_it_is(billing, cli):
    statement = "As [[D001]] and [[billing:D001]] say, unlike [[R001]]."
    code, reply = cli("unit", "create", "auth", "--kind", "C", stdin=titled("Linked", statement=statement))
    assert code == 0, reply
    assert reply["unit"]["statement"] == statement


@pytest.mark.parametrize(
    ("fields", "problem"),
    [
        ({"statement": "See [[D009]]."}, "statement: [[D009]] names no unit: the record has no unit D009"),
        (
            {"why": "See [[billing:D002]]."},
            "why: [[billing:D002]] names no unit: the record 'billing' has no unit D002",
        ),
        ({"why": "See [[nobody:D001]]."}, "there is no record named 'nobody'"),
        ({"statement": "See [[auth:D001]]."}, "statement: [[auth:D001]] names this record; write [[D001]]"),
        ({"statement": "See [[D001.01]]."}, "statement: [[D001.01]] names no unit; a link is [[D003]]"),
        ({"statement": "See [[the record]]."}, "[[the record]] names no unit"),
        ({"statement": "See [[D001."}, "statement: a [[ or ]] opens or closes no link"),
        ({"why": "See D001]]."}, "why: a [[ or ]] opens or closes no link"),
        ({"title": "As [[D001]]"}, "title: a title holds no link"),
    ],
)
@pytest.mark.parametrize("verb", ["create", "revise"])
def test_a_link_that_names_no_unit_is_refused_and_nothing_is_written(billing, repo, cli, fields, problem, verb):
    before = {path: path.read_bytes() for path in billing.parent.rglob("*") if path.is_file()}
    flags = ["--kind", "C"] if verb == "create" else ["--unit", "D002"]
    code, reply = cli("unit", verb, "auth", *flags, stdin=titled("Linked") | fields)
    assert (code, reply["error"]) == (1, "invalid_input"), reply
    assert problem in reply["message"]
    assert "[[auth:D003]]" in reply["hint"]
    assert {path: path.read_bytes() for path in billing.parent.rglob("*") if path.is_file()} == before


def test_a_unit_cannot_cite_itself(three, cli):
    code, reply = cli("unit", "revise", "auth", "--unit", "D002", stdin=titled("Hash them", why="As [[D002]] says."))
    assert code == 1
    assert "[[D002]] is the unit itself" in reply["message"]


def test_a_unit_named_in_free_text_and_not_in_a_link_is_removed(three, repo, cli):
    path = three / "D001.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"statement": "Unlike auth:R001 and R001."}))
    commit_all(repo)
    code, reply = cli("unit", "remove", "auth", "--unit", "R001")
    assert code == 0, reply


def test_a_link_in_backticks_is_an_example_that_is_not_checked_and_cites_nothing(three, repo, cli):
    example = titled("Example", statement="A link reads `[[auth:D009]]` or `[[R001]]`.", why="As in `[[x]]`.")
    code, reply = cli("unit", "create", "auth", "--kind", "C", stdin=example | {"title": "As `[[D001]]` shows"})
    assert code == 0, reply
    commit_all(repo)
    assert cli("record", "show", "auth", "--unit", "C001", "--citations")[1]["citations"]["C001"]["cites"] == []
    assert cli("unit", "remove", "auth", "--unit", "R001")[0] == 0


def test_a_backtick_in_one_field_never_pairs_with_one_in_another(three, repo, cli):
    split = titled("Split", statement="The ` key opens code. As [[R001]] says.", why="A ` closes it.")
    assert cli("unit", "create", "auth", "--kind", "C", stdin=split)[0] == 0
    commit_all(repo)
    assert cli("record", "show", "auth", "--unit", "C001", "--citations")[1]["citations"]["C001"]["cites"] == [
        "auth:R001"
    ]
    code, reply = cli("unit", "remove", "auth", "--unit", "R001")
    assert (code, reply["error"]) == (1, "not_allowed_now")
    assert "auth/C001.json names auth:R001" in reply["message"]


def test_a_link_to_a_short_name_two_records_share_is_refused(billing, repo, cli):
    twin = repo / "blueprint" / "auth" / "elsewhere" / "billing"
    twin.mkdir(parents=True)
    (twin / "record.json").write_text("{}")
    code, reply = cli("unit", "create", "auth", "--kind", "C", stdin=titled("Twin", statement="As [[billing:D001]]."))
    assert code == 1
    assert "2 records are named 'billing'" in reply["message"]
