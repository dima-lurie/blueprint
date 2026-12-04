import pytest

from blueprint.topics.model import Topic, TypeName, required

TOPICS = ["purpose", "scope", "components", "conventions", "interface", "flow", "data"]

REQUIRED = {
    "system": {"purpose": [], "scope": ["context"], "components": ["responsibilities"], "conventions": []},
    "skill": {"purpose": [], "scope": [], "interface": ["trigger", "failure"], "flow": []},
    "agent": {"purpose": [], "scope": [], "interface": ["trigger", "handoff", "failure"], "flow": []},
    "code": {"purpose": [], "scope": [], "interface": ["failure"], "data": []},
    "command": {"purpose": [], "interface": ["input", "output", "failure"]},
}


def described(cli, *types: str) -> dict:
    flags = [flag for name in types for flag in ("--type", name)]
    code, reply = cli("record", "schema", *flags)
    assert code == 0, reply
    return reply["types"]


@pytest.mark.parametrize("name", list(REQUIRED))
def test_each_type_requires_its_topics_and_under_them_its_sections(cli, name):
    topics = described(cli, name)[name]["topics"]
    # Lists, not dicts, so the order of the topics is checked too.
    assert [(topic, list(detail["sections"])) for topic, detail in topics.items()] == list(REQUIRED[name].items())


def test_the_topics_are_one_list_in_reading_order_each_described_once(cli):
    types = described(cli, *REQUIRED)
    seen: dict[str, str] = {}
    for detail in types.values():
        for topic, about in detail["topics"].items():
            assert seen.setdefault(topic, about["description"]) == about["description"]
            assert about["description"]
    assert set(seen) == set(TOPICS)
    assert [topic.value for topic in Topic] == TOPICS


def test_a_section_two_types_require_is_one_section_with_one_description(cli):
    types = described(cli, "skill", "agent", "code", "command")
    failure = {
        types[name]["topics"]["interface"]["sections"]["failure"] for name in ("skill", "agent", "code", "command")
    }
    assert len(failure) == 1


def test_a_records_required_topics_are_the_union_of_its_types_in_reading_order():
    union = required([TypeName.CODE, TypeName.AGENT])
    assert [topic.value for topic in union] == ["purpose", "scope", "interface", "flow", "data"]
    assert [section.name for section in union[Topic.INTERFACE]] == ["trigger", "handoff", "failure"]


def test_a_command_beside_a_skill_lists_the_interface_sections_in_one_order():
    union = required([TypeName.COMMAND, TypeName.SKILL])
    assert [topic.value for topic in union] == ["purpose", "scope", "interface", "flow"]
    assert [section.name for section in union[Topic.INTERFACE]] == ["trigger", "input", "output", "failure"]


def test_a_command_beside_an_agent_puts_what_goes_in_and_out_before_the_handoff():
    union = required([TypeName.AGENT, TypeName.COMMAND])
    assert [section.name for section in union[Topic.INTERFACE]] == ["trigger", "input", "output", "handoff", "failure"]


# The texts are part of what a type requires: a unit is written to answer them (decisions 77, 79 and 81).
TOPIC_TEXTS = {
    "purpose": "What it is for, and who uses it.",
    "scope": "What it covers, and what it deliberately leaves out.",
    "components": "Its parts, each with its type.",
    "conventions": "What all its parts share.",
    "interface": "What goes in and what comes out, as its caller sees it.",
    "flow": "Its steps, and where it stops for the user.",
    "data": "What it stores, where, and in what format.",
}
SECTION_TEXTS = {
    "context": "What sits outside it, and what it talks to.",
    "responsibilities": "Which part is responsible for what.",
    "trigger": "When it runs, and when it must not.",
    "input": "What it takes: its arguments, its flags, what it reads on standard input and the files it reads, "
    "each with its form.",
    "output": "What it returns, and the files it writes or changes; their format belongs to the record of what "
    "is stored.",
    "handoff": "What it leaves when it ends, and where: a file whose path is passed, not a message carrying "
    "its content.",
    "failure": "How it behaves when something fails or is refused, as its caller sees it: what it leaves behind, "
    "and how that is repaired.",
}
TYPE_TEXTS = {
    "system": "A system whose parts are other records; it holds the decisions that bind more than one.",
    "skill": "A Claude Code skill: instructions an agent follows in a session, with the user there to ask.",
    "agent": "A Claude Code subagent: a fresh context, no user to ask, and a hand-off when it ends.",
    "code": "Code, such as a program, a library or a command-line tool, as its caller sees it.",
    "command": "One command of a command-line tool, as its caller sees it.",
}


def test_each_type_topic_and_section_says_what_was_decided(cli):
    types = described(cli, *REQUIRED)
    assert {name: detail["description"] for name, detail in types.items()} == TYPE_TEXTS
    topics = {topic: about["description"] for detail in types.values() for topic, about in detail["topics"].items()}
    sections = {
        section: text
        for detail in types.values()
        for about in detail["topics"].values()
        for section, text in about["sections"].items()
    }
    assert topics == TOPIC_TEXTS
    assert sections == SECTION_TEXTS
