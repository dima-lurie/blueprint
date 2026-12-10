import pytest
from pydantic import ValidationError

from blueprint.links.model import PLANNED, LinksFile, Place, UnitState

FINGERPRINT = "0123456789abcdef"


def place(file: str, start: int, end: int, name: str | None = None) -> Place:
    return Place(file=file, start=start, end=end, name=name, fingerprint=FINGERPRINT)


def test_a_planned_links_file_has_every_field_with_its_lists_empty_and_no_revision():
    assert PLANNED.stored() == {"state": "planned", "revision": None, "anchors": [], "proofs": [], "references": {}}


@pytest.mark.parametrize(
    "fields",
    [
        {"revision": 1},
        {"anchors": [place("a.py", 1, 2)]},
        {"proofs": [place("a.py", 1, 2)]},
        {"references": {"auth:D003": "D003.02"}},
    ],
)
def test_a_planned_unit_has_nothing_linked(fields):
    with pytest.raises(ValidationError, match="a planned unit has no revision"):
        LinksFile.model_validate(PLANNED.model_dump() | fields)


def test_a_place_ends_at_or_after_its_start():
    assert place("a.py", 3, 3).end == 3
    with pytest.raises(ValidationError, match="end comes before start"):
        place("a.py", 3, 2)


def test_places_and_references_are_written_sorted_and_keys_in_a_fixed_order():
    links = LinksFile(
        state=UnitState.IMPLEMENTED,
        revision=2,
        anchors=[place("b.py", 1, 4), place("a.py", 9, 12, name="check"), place("a.py", 2, 5)],
        proofs=[],
        references={"zeta:D001": "D001.01", "auth:D003": "D003.02"},
    )
    stored: dict = links.stored()
    assert list(stored) == ["state", "revision", "anchors", "proofs", "references"]
    assert [(found["file"], found["start"]) for found in stored["anchors"]] == [("a.py", 2), ("a.py", 9), ("b.py", 1)]
    assert list(stored["anchors"][1]) == ["file", "start", "end", "name", "fingerprint"]
    assert "name" not in stored["anchors"][0]
    assert list(stored["references"]) == ["auth:D003", "zeta:D001"]
