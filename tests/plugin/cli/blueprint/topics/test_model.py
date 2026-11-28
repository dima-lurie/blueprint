import pytest

from blueprint.topics.model import Topic, TypeName, required

TOPICS = ["purpose", "scope", "components", "conventions", "interface", "flow", "data"]

REQUIRED = {
    "system": {"purpose": [], "scope": ["context"], "components": ["responsibilities"], "conventions": []},
    "skill": {"purpose": [], "scope": [], "interface": ["trigger", "failure"], "flow": []},
    "agent": {"purpose": [], "scope": [], "interface": ["trigger", "handoff", "failure"], "flow": []},
    "code": {"purpose": [], "scope": [], "interface": ["failure"], "data": []},
}


def described(cli, *types: str) -> dict:
    flags = [flag for name in types for flag in ("--type", name)]
    code, reply = cli("record", "schema", *flags)
    assert code == 0, reply
    return reply["types"]


@pytest.mark.parametrize("name", list(REQUIRED))
def test_each_type_requires_its_topics_and_under_them_its_sections(cli, name):
    topics = described(cli, name)[name]["topics"]
    assert {topic: list(detail["sections"]) for topic, detail in topics.items()} == REQUIRED[name]


def test_the_topics_are_one_list_in_reading_order_each_described_once(cli):
    types = described(cli, *REQUIRED)
    seen: dict[str, str] = {}
    for detail in types.values():
        for topic, about in detail["topics"].items():
            assert seen.setdefault(topic, about["description"]) == about["description"]
            assert about["description"]
    assert sorted(seen, key=TOPICS.index) == [topic for topic in TOPICS if topic in seen]
    assert set(seen) == set(TOPICS)


def test_a_section_two_types_require_is_one_section_with_one_description(cli):
    types = described(cli, "skill", "agent", "code")
    failure = {types[name]["topics"]["interface"]["sections"]["failure"] for name in ("skill", "agent", "code")}
    assert len(failure) == 1


def test_a_records_required_topics_are_the_union_of_its_types_in_reading_order():
    union = required([TypeName.CODE, TypeName.AGENT])
    assert [topic.value for topic in union] == ["purpose", "scope", "interface", "flow", "data"]
    assert [section.name for section in union[Topic.INTERFACE]] == ["trigger", "handoff", "failure"]
