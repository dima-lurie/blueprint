import pytest

from tests.plugin.cli.blueprint.support import AUTH, NO_DATA, RETRIES, outline_file


@pytest.fixture
def auth(repo, cli) -> None:
    cli("record", "create", stdin=AUTH)


@pytest.mark.parametrize(
    ("outline", "problem"),
    [
        ({"sections": [RETRIES | {"topic": "flow"}]}, "sections.0: the record's types do not require the topic flow"),
        ({"sections": [RETRIES | {"name": "failure"}]}, "sections.0: interface / failure is required by the types"),
        ({"not_applicable": [NO_DATA | {"topic": "flow"}]}, "not_applicable.0: flow is not required"),
        (
            {"not_applicable": [NO_DATA | {"topic": "interface", "section": "trigger"}]},
            "not_applicable.0: interface / trigger is not required",
        ),
        (
            {"sections": [RETRIES], "not_applicable": [NO_DATA | {"topic": "interface", "section": "retries"}]},
            "not_applicable.0: interface / retries is not required",
        ),
    ],
)
def test_what_the_types_do_not_require_is_refused_and_nothing_is_written(repo, auth, cli, outline, problem):
    code, reply = cli("outline", "revise", "auth", stdin=outline)
    assert (code, reply["error"]) == (1, "invalid_input")
    assert problem in reply["message"]
    assert "(code) require: purpose, scope, interface, interface / failure, data." in reply["hint"]
    assert not outline_file(repo).exists()


def test_every_problem_is_named_at_once(repo, auth, cli):
    outline = {
        "sections": [RETRIES, RETRIES | {"topic": "flow"}],
        "not_applicable": [NO_DATA | {"topic": "conventions"}, NO_DATA],
    }
    code, reply = cli("outline", "revise", "auth", stdin=outline)
    assert (code, reply["error"]) == (1, "invalid_input")
    assert "sections.1:" in reply["message"]
    assert "not_applicable.0:" in reply["message"]
    assert "sections.0:" not in reply["message"]
    assert "not_applicable.1:" not in reply["message"]


def test_a_required_topic_or_section_may_be_marked_and_a_section_declared_under_a_required_topic(repo, cli):
    cli("record", "create", stdin=AUTH | {"types": ["system", "agent"]})
    outline = {
        "sections": [{"topic": "conventions", "name": "naming", "description": "How things are named."}],
        "not_applicable": [
            {"topic": "scope", "section": "context", "reason": "Nothing sits around it."},
            {"topic": "interface", "section": "handoff", "reason": "It leaves nothing."},
            {"topic": "flow", "reason": "It has one step."},
        ],
    }
    code, reply = cli("outline", "revise", "auth", stdin=outline)
    assert code == 0, reply
    assert reply["outline"] == outline
