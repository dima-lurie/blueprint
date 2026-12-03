import json

import pytest

from tests.plugin.cli.blueprint.support import (
    AUTH,
    NO_DATA,
    SYSTEM,
    add_unit,
    edit_record,
    outline_file,
    record_file,
    unit_file,
)

REVISE = "unit revise auth --unit D001"
PLACES = [("purpose", None), ("scope", None), ("interface", "failure"), ("data", None)]


@pytest.fixture
def auth(repo, cli) -> None:
    cli("record", "create", stdin=AUTH)


def cover_all(cli, short_name: str = "auth") -> None:
    for index, (topic, section) in enumerate(PLACES):
        unit = {"title": f"unit {index}", "statement": "A statement.", "why": "A reason.", "topic": topic}
        code, reply = cli(
            "unit", "create", short_name, "--kind", "D", stdin=unit | ({"section": section} if section else {})
        )
        assert code == 0, reply


def validated(cli, *argv: str) -> dict:
    code, reply = cli("record", "validate", *argv)
    assert code == 0, reply
    return reply


def issues(cli) -> list[dict]:
    reply = validated(cli, "auth")
    assert reply["valid"] is (not reply["issues"])
    return reply["issues"]


def kinds(found: list[dict]) -> list[str]:
    return [issue["kind"] for issue in found]


def test_a_new_planned_record_is_valid(repo, auth, cli):
    reply = validated(cli, "auth")
    assert set(reply) == {"status", "folder", "valid", "issues", "next"}
    assert (reply["folder"], reply["valid"], reply["issues"]) == (str(repo / "blueprint" / "auth"), True, [])


def test_a_built_record_that_covers_its_outline_is_valid(repo, auth, cli):
    cover_all(cli)
    edit_record(repo, status="built")
    assert issues(cli) == []


def test_a_valid_unit_file_written_by_hand_passes(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="purpose")
    assert issues(cli) == []


def test_a_built_record_names_each_place_nothing_covers_and_a_planned_one_none(repo, auth, cli):
    edit_record(repo, status="built")
    outline_file(repo).write_text(json.dumps({"not_applicable": [NO_DATA]}))
    found = issues(cli)
    assert kinds(found) == ["coverage"] * 4
    assert [issue["problem"].split(",")[0] for issue in found] == [
        "No unit covers purpose",
        "No unit covers scope",
        "No unit covers interface",
        "No unit covers interface / failure",
    ]
    assert "unit create auth" in found[0]["fix"]
    assert "outline revise auth" in found[0]["fix"]
    assert "file" not in found[0]

    edit_record(repo, status="planned")
    assert issues(cli) == []


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("{", "is not valid JSON"),
        (json.dumps(AUTH | {"schema_version": 1, "next_number": {"D": 1, "C": 1, "R": 1}, "status": "done"}), "status"),
        (json.dumps(AUTH | {"schema_version": 1, "next_number": {"D": 1, "C": 1, "R": 1}, "short_name": "b"}), "'b'"),
    ],
)
def test_a_faulty_record_file_is_an_issue_and_the_units_are_still_checked(repo, auth, cli, text, named):
    record_file(repo).write_text(text)
    add_unit(repo, "D001", title="")
    first, second = issues(cli)
    assert (first["file"], first["kind"]) == ("record.json", "record_file")
    assert named in first["problem"] + first["fix"]
    assert "The counters, parent, outline.json, the units' places and the coverage were not checked" in first["fix"]
    # The counter is unknown, so D001 is no counter issue; its own fault is still found.
    assert (second["file"], second["unit"], second["kind"]) == ("D001.json", "D001", "unit_file")


def test_a_unit_at_or_above_its_counter_is_an_issue_for_each_kind(repo, auth, cli):
    add_unit(repo, "D002")
    add_unit(repo, "R001")
    found = issues(cli)
    assert kinds(found) == ["counter", "counter"]
    assert [issue["file"] for issue in found] == ["record.json", "record.json"]
    assert "next_number.D has to be 3" in found[0]["fix"]
    assert "next_number.R has to be 2" in found[1]["fix"]


@pytest.mark.parametrize(
    ("fields", "named", "fix"),
    [
        ({"title": "t" * 89}, "title: String should have at most 80 characters (it has 89)", REVISE),
        ({"statement": 5}, "statement", REVISE),
        ({"extra": 1}, "extra", REVISE),
        ({"topic": "weather"}, "topic", REVISE),
        ({"id": "D002.01"}, "D002.01 is not a revision of D001", "repaired by hand"),
    ],
)
def test_a_unit_file_that_does_not_fit_the_model_is_an_issue_with_its_repair(repo, auth, cli, fields, named, fix):
    edit_record(repo, next_number={"D": 3, "C": 1, "R": 1})
    add_unit(repo, "D001", **fields)
    add_unit(repo, "D002")
    [issue] = issues(cli)
    assert (issue["file"], issue["unit"], issue["kind"]) == ("D001.json", "D001", "unit_file")
    assert named in issue["problem"]
    assert fix in issue["fix"]


def test_a_unit_file_that_is_not_json_is_an_issue(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    unit_file(repo, "D001").write_text("{")
    [issue] = issues(cli)
    assert (issue["unit"], issue["kind"]) == ("D001", "unit_file")
    assert "repaired by hand" in issue["fix"]


@pytest.mark.parametrize("name", ["d001.json", "D001.JSON", "c012.Json"])
def test_a_file_named_as_a_unit_in_another_case_is_an_issue(repo, auth, cli, name):
    (repo / "blueprint" / "auth" / name).write_text("{}")
    [issue] = issues(cli)
    assert (issue["file"], issue["kind"]) == (name, "file_name")
    assert "unit" not in issue
    assert f"{name[:4].upper()}.json" in issue["fix"]


def test_other_files_in_the_folder_are_no_issue(repo, auth, cli):
    folder = repo / "blueprint" / "auth"
    (folder / "notes.json").write_text("{}")
    (folder / "D1.json").write_text("{}")
    (folder / "d001.json").mkdir()
    assert issues(cli) == []


def test_of_has_to_name_another_unit_that_is_there_and_not_lead_back(repo, auth, cli):
    edit_record(repo, next_number={"D": 6, "C": 1, "R": 1})
    add_unit(repo, "D001", of="D001")
    add_unit(repo, "D002", of="D009")
    add_unit(repo, "D003", of="D004")
    add_unit(repo, "D004", of="D003")
    add_unit(repo, "D005", of="D003")
    found = issues(cli)
    assert kinds(found) == ["reference"] * 4
    assert [(issue["unit"], issue["problem"]) for issue in found] == [
        ("D001", "of: D001 cannot belong to itself."),
        ("D002", "of: the record has no unit D009."),
        ("D003", "of: D004 leads back to D003, so these units belong to each other in a circle."),
        ("D004", "of: D003 leads back to D004, so these units belong to each other in a circle."),
    ]
    assert "unit revise auth --unit D002" in found[1]["fix"]


def test_of_may_name_a_unit_whose_file_is_faulty(repo, auth, cli):
    edit_record(repo, next_number={"D": 3, "C": 1, "R": 1})
    add_unit(repo, "D001", title="")
    add_unit(repo, "D002", of="D001")
    assert kinds(issues(cli)) == ["unit_file"]


def test_a_parent_has_to_be_a_system_record_that_exists(repo, cli):
    cli("record", "create", stdin=SYSTEM)
    cli("record", "create", stdin=AUTH | {"parent": "blueprint"})
    assert issues(cli) == []

    record_file(repo, "blueprint").write_text(
        json.dumps(SYSTEM | {"types": ["code"], "schema_version": 1, "next_number": {"D": 1, "C": 1, "R": 1}})
    )
    [issue] = issues(cli)
    assert (issue["file"], issue["kind"]) == ("record.json", "reference")
    assert issue["problem"] == "parent: 'blueprint' is not a record with the type system."

    edit_record(repo, parent="billing")
    [issue] = issues(cli)
    assert issue["problem"] == "parent: there is no record named 'billing'."
    assert "Records here: auth, blueprint." in issue["fix"]


def test_a_parent_whose_own_file_is_faulty_is_reported_on_the_parent(repo, cli):
    cli("record", "create", stdin=SYSTEM)
    cli("record", "create", stdin=AUTH | {"parent": "blueprint"})
    record_file(repo, "blueprint").write_text("{")
    assert issues(cli) == []
    assert kinds(validated(cli, "blueprint")["issues"]) == ["record_file"]


def test_a_parent_need_not_list_the_record_among_its_components(repo, cli):
    cli("record", "create", stdin=SYSTEM | {"components": ["billing"]})
    cli("record", "create", stdin=AUTH | {"parent": "blueprint"})
    assert validated(cli)["valid"] is True


def test_a_misplaced_unit_is_an_issue_with_the_problem_and_fix_of_record_show(repo, auth, cli):
    # What a merge of two valid branches leaves: one marked the topic, the other placed a unit there.
    edit_record(repo, next_number={"D": 3, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="data")
    add_unit(repo, "D002", of="D001")
    outline_file(repo).write_text(json.dumps({"not_applicable": [NO_DATA]}))
    [issue] = issues(cli)
    assert (issue["file"], issue["unit"], issue["kind"]) == ("D001.json", "D001", "place")
    _, shown = cli("record", "show", "auth")
    assert shown["misplaced"] == {"D001": {"problem": issue["problem"], "fix": issue["fix"]}}
    assert issue["problem"] == "data is marked not applicable"


def test_a_faulty_outline_is_an_issue_and_hides_places_and_coverage(repo, auth, cli):
    edit_record(repo, status="built", next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="interface", section="retries")
    outline_file(repo).write_text(json.dumps({"declared_sections": [{"topic": "flow", "section": "x"}]}))
    [issue] = issues(cli)
    assert (issue["file"], issue["kind"]) == ("outline.json", "outline")
    assert "description" in issue["problem"]
    assert "outline revise auth" in issue["fix"]
    assert "places and the coverage were not checked" in issue["fix"]


def test_every_fault_of_a_record_is_in_one_reply_in_a_fixed_order(repo, auth, cli):
    edit_record(repo, status="built", parent="billing")
    add_unit(repo, "D001", topic="flow")
    add_unit(repo, "D002", title="")
    add_unit(repo, "C001", of="C005")
    (repo / "blueprint" / "auth" / "r001.json").write_text("{}")
    found = issues(cli)
    assert kinds(found) == [
        "counter",
        "counter",
        "reference",
        "place",
        *["coverage"] * 5,
        "unit_file",
        "file_name",
        "reference",
    ]
    assert set(found[0]) == {"file", "kind", "problem", "fix"}
    assert list(found[3]) == ["file", "unit", "kind", "problem", "fix"]


def test_without_a_name_every_record_is_checked_and_only_the_broken_are_summarised(repo, auth, cli):
    cli("record", "create", stdin=SYSTEM)
    reply = validated(cli)
    assert (reply["valid"], reply["checked"], reply["invalid"]) == (True, 2, {})

    add_unit(repo, "D001", title="")
    add_unit(repo, "D002", of="D007")
    reply = validated(cli)
    assert reply["valid"] is False
    assert reply["checked"] == 2
    assert reply["invalid"] == {"auth": {"issues": 3, "kinds": {"counter": 1, "unit_file": 1, "reference": 1}}}
    assert "record validate <short_name>" in reply["detail"]
    assert "issues" not in reply


def test_a_repository_with_no_records_is_valid(repo, cli):
    reply = validated(cli)
    assert (reply["valid"], reply["checked"]) == (True, 0)


def test_a_record_folder_whose_name_is_no_short_name_is_invalid_in_the_summary(repo, auth, cli):
    record_file(repo).parent.rename(repo / "blueprint" / "Auth_2")
    reply = validated(cli)
    assert reply["invalid"] == {"Auth_2": {"issues": 1, "kinds": {"record_file": 1}}}
    code, refused = cli("record", "validate", "Auth_2")
    assert (code, refused["error"]) == (1, "invalid_input")
    assert "short name" in refused["hint"]


def test_a_record_from_a_newer_blueprint_fails_the_call(repo, auth, cli):
    cli("record", "create", stdin=SYSTEM)
    edit_record(repo, schema_version=2)
    for argv in (["auth"], []):
        code, reply = cli("record", "validate", *argv)
        assert (code, reply["error"]) == (1, "environment")
        assert "update" in reply["hint"]


def test_a_parent_from_a_newer_blueprint_fails_the_call(repo, cli):
    cli("record", "create", stdin=SYSTEM)
    cli("record", "create", stdin=AUTH | {"parent": "blueprint"})
    record_file(repo, "blueprint").write_text(json.dumps({"schema_version": 2}))
    code, reply = cli("record", "validate", "auth")
    assert (code, reply["error"]) == (1, "environment")


def test_a_record_that_is_not_there_is_not_found(repo, auth, cli):
    code, reply = cli("record", "validate", "billing")
    assert (code, reply["error"]) == (1, "not_found")
    assert "auth" in reply["hint"]


@pytest.mark.parametrize("argv", [["auth", "billing"], [""], ["../auth"], ["auth", "--unit", "D001"]])
def test_an_extra_or_malformed_argument_is_refused(repo, auth, cli, argv):
    code, reply = cli("record", "validate", *argv)
    assert (code, reply["error"]) == (1, "invalid_input")


def test_validating_writes_nothing_and_a_repeat_answers_the_same(repo, auth, cli):
    add_unit(repo, "D001")
    folder = repo / "blueprint" / "auth"
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    assert validated(cli, "auth") == validated(cli, "auth")
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before


def test_a_broken_record_is_validated_with_the_status_ok_since_its_faults_are_the_answer(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    unit_file(repo, "D001").write_text("{")
    outline_file(repo).write_text("{")
    code, reply = cli("record", "validate", "auth")
    assert (code, reply["status"], reply["valid"]) == (0, "ok", False)
    assert "hint" not in reply
    code, reply = cli("record", "validate")
    assert (code, reply["status"], reply["valid"]) == (0, "ok", False)
    # The same record is partial when it is shown: there the faulty files are left out of the answer.
    code, reply = cli("record", "show", "auth")
    assert (code, reply["status"]) == (0, "partial")
