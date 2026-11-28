import json

import pytest

from tests.plugin.cli.blueprint.support import AUTH, NO_DATA, RETRIES, outline_file


@pytest.fixture
def auth(repo, cli) -> None:
    cli("record", "create", stdin=AUTH)


def revised(cli, outline: object) -> tuple[int, dict]:
    return cli("outline", "revise", "auth", stdin=outline)


def test_the_schema_holds_the_sections_and_the_marks_with_their_limits(cli):
    code, reply = cli("outline", "schema")
    assert code == 0, reply
    assert set(reply["schema"]["properties"]) == {"sections", "not_applicable"}
    told = json.dumps(reply["schema"])
    assert '"maxLength": 300' in told
    for trace in ("330", "toleran", "trim", "strip"):
        assert trace not in told


@pytest.mark.parametrize(
    ("outline", "named"),
    [
        ({"not_applicable": [{"topic": "data"}]}, "not_applicable.0.reason"),
        ({"not_applicable": [NO_DATA | {"reason": "   "}]}, "not_applicable.0.reason"),
        ({"not_applicable": [NO_DATA | {"reason": "two\nlines"}]}, "not_applicable.0.reason"),
        ({"not_applicable": [NO_DATA | {"reason": "x" * 331}]}, "not_applicable.0.reason"),
        ({"sections": [RETRIES | {"description": "x" * 331}]}, "sections.0.description"),
        ({"sections": [RETRIES | {"name": "Retries"}]}, "sections.0.name"),
        ({"sections": [RETRIES | {"name": "../retries"}]}, "sections.0.name"),
        ({"sections": [RETRIES | {"name": "a" * 41}]}, "sections.0.name"),
        ({"sections": [RETRIES | {"topic": "testing"}]}, "sections.0.topic"),
        ({"sections": [RETRIES, RETRIES | {"description": "Another."}]}, "sections"),
        ({"not_applicable": [NO_DATA, NO_DATA | {"reason": "Another."}]}, "not_applicable"),
        ({"sections": [RETRIES | {"extra": 1}]}, "sections.0.extra"),
        ({"marks": []}, "marks"),
        ([], "input"),
    ],
)
def test_an_outline_that_does_not_fit_the_model_is_refused_and_nothing_is_written(repo, auth, cli, outline, named):
    code, reply = revised(cli, outline)
    assert (code, reply["error"]) == (1, "invalid_input")
    assert f"{named}:" in reply["message"]
    assert "outline schema" in reply["hint"]
    assert not outline_file(repo).exists()


def test_a_mark_under_a_marked_topic_is_refused_since_the_topic_mark_covers_it(repo, auth, cli):
    marks = [{"topic": "interface", "reason": "It has no caller."}, {"topic": "interface", "section": "failure"}]
    code, reply = revised(cli, {"not_applicable": [marks[0], marks[1] | {"reason": "Nothing fails."}]})
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "already covers interface / failure" in reply["message"]


def test_a_text_a_little_over_its_limit_is_accepted_and_trimmed(repo, auth, cli):
    long = "x" * 330
    code, reply = revised(cli, {"sections": [RETRIES | {"description": f"  {long} "}], "not_applicable": [NO_DATA]})
    assert code == 0, reply
    assert reply["outline"]["sections"][0]["description"] == long
