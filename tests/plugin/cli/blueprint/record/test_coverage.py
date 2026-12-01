import json

import pytest

from tests.plugin.cli.blueprint.support import AUTH, NO_DATA, RETRIES, add_unit, edit_record, outline_file


@pytest.fixture
def auth(repo, cli) -> None:
    cli("record", "create", stdin=AUTH)


def made(cli, kind: str, title: str, **fields: str) -> None:
    unit = {"title": title, "statement": "A statement.", "why": "A reason."} | fields
    code, reply = cli("unit", "create", "auth", "--kind", kind, stdin=unit)
    assert code == 0, reply


def shown(cli, *flags: str) -> dict:
    code, reply = cli("record", "show", "auth", *flags)
    assert code == 0, reply
    return reply


def places(reply: dict) -> dict[str, list[str]]:
    found = {}
    for topic in reply["outline"]:
        found[topic["topic"]] = topic["units"]
        for section in topic["sections"]:
            found[f"{topic['topic']} / {section['section']}"] = section["units"]
    return found


def missing(reply: dict) -> list[str]:
    return [" / ".join(place.values()) for place in reply["missing"]]


def test_a_new_record_has_its_types_outline_and_all_of_it_is_missing(auth, cli):
    reply = shown(cli)
    assert places(reply) == {"purpose": [], "scope": [], "interface": [], "interface / failure": [], "data": []}
    assert missing(reply) == ["purpose", "scope", "interface", "interface / failure", "data"]
    interface = reply["outline"][2]
    assert interface["description"] == "What goes in and what comes out, as its caller sees it."
    assert interface["sections"][0]["required"] is True
    assert interface["sections"][0]["description"].startswith("How it behaves when something fails")


def test_each_unit_is_in_its_place_and_a_unit_with_of_sits_with_its_parent(auth, cli):
    made(cli, "D", "one", topic="purpose")
    made(cli, "D", "two", topic="interface", section="failure")
    made(cli, "C", "three", of="D002")
    made(cli, "R", "four", of="C001")
    made(cli, "D", "five")
    reply = shown(cli)
    assert places(reply)["purpose"] == ["D001"]
    assert places(reply)["interface / failure"] == ["D002", "C001", "R001"]
    assert missing(reply) == ["scope", "data"]
    assert "D003" not in json.dumps(reply["outline"])


def test_a_unit_in_a_section_covers_its_topic_but_not_the_other_sections(repo, cli):
    cli("record", "create", stdin=AUTH | {"types": ["agent"]})
    made(cli, "D", "one", topic="interface", section="trigger")
    assert missing(shown(cli)) == ["purpose", "scope", "interface / handoff", "interface / failure", "flow"]


def test_a_section_two_types_require_is_one_place(repo, cli):
    cli("record", "create", stdin=AUTH | {"types": ["code", "skill"]})
    reply = shown(cli)
    assert [topic["topic"] for topic in reply["outline"]] == ["purpose", "scope", "interface", "flow", "data"]
    assert [section["section"] for section in reply["outline"][2]["sections"]] == ["trigger", "failure"]


def test_a_declared_section_is_in_the_outline_and_never_missing(auth, cli):
    cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    reply = shown(cli)
    retries = reply["outline"][2]["sections"][1]
    assert retries == {"section": "retries", "description": RETRIES["description"], "required": False, "units": []}
    assert "interface / retries" not in missing(reply)


def test_a_mark_is_carried_by_its_place_and_on_a_topic_covers_its_sections(auth, cli):
    marks = [{"topic": "interface", "reason": "It has no caller."}, NO_DATA]
    cli("outline", "revise", "auth", stdin={"not_applicable": marks})
    reply = shown(cli)
    assert reply["outline"][2]["not_applicable"] == "It has no caller."
    assert "not_applicable" not in reply["outline"][2]["sections"][0]
    assert reply["outline"][3]["not_applicable"] == "It stores nothing."
    assert missing(reply) == ["purpose", "scope"]


def test_a_mark_on_a_section_is_carried_by_the_section(auth, cli):
    mark = {"topic": "interface", "section": "failure", "reason": "Nothing fails."}
    cli("outline", "revise", "auth", stdin={"not_applicable": [mark]})
    reply = shown(cli)
    assert reply["outline"][2]["sections"][0]["not_applicable"] == "Nothing fails."
    assert "not_applicable" not in reply["outline"][2]
    assert missing(reply) == ["purpose", "scope", "interface", "data"]


def test_coverage_counts_every_unit_when_unit_names_some(auth, cli):
    made(cli, "D", "one", topic="purpose")
    made(cli, "D", "two")
    reply = shown(cli, "--unit", "D002")
    assert list(reply["units"]) == ["D002"]
    assert places(reply)["purpose"] == ["D001"]
    assert "purpose" not in missing(reply)


@pytest.mark.parametrize(
    ("place", "problem", "outline_fix"),
    [
        ({"topic": "flow"}, "the record's types do not require the topic flow", None),
        (
            {"topic": "interface", "section": "retries"},
            "the topic interface has no section retries",
            "declare the section retries under interface",
        ),
        ({"topic": "data"}, "data is marked not applicable", "remove the mark on data"),
    ],
)
def test_a_unit_whose_place_the_record_does_not_allow_is_returned_as_misplaced_and_covers_nothing(
    repo, auth, cli, place, problem, outline_fix
):
    cli("outline", "revise", "auth", stdin={"not_applicable": [NO_DATA]})
    edit_record(repo, next_number={"D": 2, "C": 2, "R": 1})
    add_unit(repo, "D001", **place)
    add_unit(repo, "C001", of="D001")
    reply = shown(cli)
    assert list(reply["units"]) == ["D001", "C001"]
    assert list(reply["misplaced"]) == ["D001"]
    assert reply["misplaced"]["D001"]["problem"] == problem
    fix = reply["misplaced"]["D001"]["fix"]
    assert "unit revise auth --unit D001" in fix
    if outline_fix is None:
        assert "outline revise" not in fix
    else:
        assert f"{outline_fix} with `blueprint outline revise auth`" in fix
    assert all(not units for units in places(reply).values())
    assert missing(reply) == ["purpose", "scope", "interface", "interface / failure"]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("{", "Invalid JSON"),
        (json.dumps({"declared_sections": [RETRIES | {"topic": "flow"}]}), "do not require the topic flow"),
        (json.dumps({"not_applicable": [{"topic": "data"}]}), "not_applicable.0.reason"),
    ],
)
def test_a_faulty_outline_is_reported_and_the_outline_is_the_one_the_types_give(repo, auth, cli, text, problem):
    cli("outline", "revise", "auth", stdin={"declared_sections": [RETRIES]})
    made(cli, "D", "one", topic="interface", section="retries")
    made(cli, "D", "two", topic="purpose")
    outline_file(repo).write_text(text)
    reply = shown(cli)
    faulty = reply["faulty_outline"]
    assert problem in faulty["problems"]
    assert "outline revise auth" in faulty["fix"]
    assert faulty["content"] == (text if text == "{" else json.loads(text))
    assert list(reply["units"]) == ["D001", "D002"]
    assert "interface / retries" not in places(reply)
    assert places(reply)["purpose"] == ["D002"]
    assert list(reply["misplaced"]) == ["D001"]
    assert missing(reply) == ["scope", "interface", "interface / failure", "data"]


def test_the_text_form_names_what_is_misplaced_and_a_faulty_outline_in_fields(repo, auth, cli):
    edit_record(repo, next_number={"D": 2, "C": 1, "R": 1})
    add_unit(repo, "D001", topic="flow")
    outline_file(repo).write_text("[]")
    code, reply = cli("record", "show", "auth", "--format", "text")
    assert code == 0, reply
    assert set(reply) == {"ok", "record", "folder", "text", "misplaced", "faulty_outline", "next"}
