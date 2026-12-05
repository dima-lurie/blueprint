from dataclasses import dataclass

from blueprint.outline.model import Outline, place_name
from blueprint.topics.model import Topic, TypeName, required


@dataclass(frozen=True)
class Slot:
    name: str
    description: str
    required: bool


@dataclass(frozen=True)
class PlaceProblem:
    text: str
    # What outline.json would have to say for the place to be allowed; None when no outline can allow it.
    outline_change: str | None


@dataclass(frozen=True)
class Places:
    # The outline a record's types give it, adjusted by the record's outline.json: each topic with its sections.
    topics: dict[Topic, list[Slot]]
    marks: dict[tuple[Topic, str | None], str]

    def marked(self, topic: Topic, section: str | None) -> str | None:
        # A mark on a topic covers its sections.
        return self.marks.get((topic, None)) or (self.marks.get((topic, section)) if section is not None else None)

    def problem(self, topic: Topic, section: str | None) -> PlaceProblem | None:
        if topic not in self.topics:
            return PlaceProblem(f"the record's types do not require the topic {topic.value}", None)
        if section is not None and section not in {slot.name for slot in self.topics[topic]}:
            # A section is not declared under a marked topic (outline-revise:D002), so the mark has to go as well.
            unmark = f"remove the mark on {topic.value} and " if self.marks.get((topic, None)) else ""
            return PlaceProblem(
                f"the topic {topic.value} has no section {section}",
                f"{unmark}declare the section {section} under {topic.value}",
            )
        if self.marked(topic, section) is not None:
            # The mark may be on the topic, covering the section.
            where = place_name(topic, None if self.marks.get((topic, None)) else section)
            return PlaceProblem(f"{place_name(topic, section)} is marked not applicable", f"remove the mark on {where}")
        return None

    def order(self) -> list[tuple[Topic, str | None]]:
        return [
            (topic, section) for topic, slots in self.topics.items() for section in (None, *(s.name for s in slots))
        ]

    def listed(self) -> str:
        names = [place_name(*place) for place in self.order() if self.marked(*place) is None]
        return ", ".join(names) or "none"


def required_places(types: list[TypeName]) -> Places:
    return Places(
        {
            topic: [Slot(section.name, section.description, required=True) for section in sections]
            for topic, sections in required(types).items()
        },
        {},
    )


def problems(types: list[TypeName], outline: Outline) -> list[str]:
    needed = required_places(types).topics
    found = []
    marked = {mark.topic for mark in outline.not_applicable if mark.section is None}
    for index, declared in enumerate(outline.declared_sections):
        where = place_name(declared.topic, declared.section)
        if declared.topic not in needed:
            found.append(
                f"declared_sections.{index}: the record's types do not require the topic {declared.topic.value}"
            )
        elif declared.section in {slot.name for slot in needed[declared.topic]}:
            found.append(f"declared_sections.{index}: {where} is required by the types already")
        elif declared.topic in marked:
            # No unit could be placed in it: the mark on its topic covers it.
            found.append(f"declared_sections.{index}: {where} is under {declared.topic.value}, marked not applicable")
    for index, mark in enumerate(outline.not_applicable):
        where = place_name(mark.topic, mark.section)
        if mark.topic not in needed or (
            mark.section is not None and mark.section not in {slot.name for slot in needed[mark.topic]}
        ):
            found.append(f"not_applicable.{index}: {where} is not required, so there is nothing to mark")
    return found


def applied(types: list[TypeName], outline: Outline) -> Places:
    # The caller has checked the outline against the types (problems() is empty).
    places = required_places(types)
    for declared in outline.declared_sections:
        places.topics[declared.topic].append(Slot(declared.section, declared.description, required=False))
    marks = {(mark.topic, mark.section): mark.reason for mark in outline.not_applicable}
    return Places(places.topics, marks)
