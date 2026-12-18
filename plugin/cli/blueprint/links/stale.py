import json
import re
from dataclasses import dataclass

from pathlib import Path

from blueprint.links.code import fingerprint, lines_of
from blueprint.links.model import LinksFile, Place
from blueprint.shared.described import DescribedEnum
from blueprint.unit.model import ID_PATTERN, unit_revision

ID = re.compile(ID_PATTERN)


class PlaceState(DescribedEnum):
    INTACT = "intact", "The lines are where they were, as they were."
    CHANGED = "changed", "The lines are not as they were: their fingerprint differs."
    LOST = "lost", "The lines cannot be found: their file is gone, or has fewer lines."


class Reason(DescribedEnum):
    ANCHOR_CHANGED = "anchor_changed", "The code of an anchor was edited."
    ANCHOR_LOST = "anchor_lost", "The code of an anchor cannot be found."
    PROOF_CHANGED = "proof_changed", "The test of a proof was edited."
    PROOF_LOST = "proof_lost", "The test of a proof cannot be found."
    UNIT_REVISED = "unit_revised", "The unit has a newer revision than the one its code was linked against."
    CITED_UNIT_REVISED = "cited_unit_revised", "A unit it cites has another revision than the one kept, or is gone."


REASONS = {
    ("anchor", PlaceState.CHANGED): Reason.ANCHOR_CHANGED,
    ("anchor", PlaceState.LOST): Reason.ANCHOR_LOST,
    ("proof", PlaceState.CHANGED): Reason.PROOF_CHANGED,
    ("proof", PlaceState.LOST): Reason.PROOF_LOST,
}


@dataclass(frozen=True)
class Followed:
    # An anchor or a proof, and what became of it.
    kind: str
    place: Place
    state: PlaceState
    now: tuple[str, int, int] | None

    def shown(self) -> dict[str, object]:
        file, start, end = self.place.key
        return {
            "kind": self.kind,
            "file": file,
            "start": start,
            "end": end,
            **({"name": self.place.name} if self.place.name else {}),
            "state": self.state.value,
            "now": None if self.now is None else {"file": self.now[0], "start": self.now[1], "end": self.now[2]},
        }


@dataclass(frozen=True)
class Unit:
    # A linked unit, as the check needs it: where its files are, and what its links file holds.
    name: str  # auth:D003
    unit_path: str  # from the repository root
    links: LinksFile
    # Where each unit it cites keeps its file, from the repository root, or None for one no record holds.
    cited_paths: dict[str, str | None]


# What unit_id gives for a unit file that is there and cannot be read: it is reported as faulty, not as revised.
UNREADABLE = "unreadable"


@dataclass(frozen=True)
class Verdict:
    places: list[Followed]
    # The unit's id now, None when its file is gone, or UNREADABLE.
    own_now: str | None
    cited_now: dict[str, str | None]

    def reasons(self, unit: Unit) -> list[Reason]:
        found = {REASONS[place.kind, place.state] for place in self.places if (place.kind, place.state) in REASONS}
        if (
            self.revision_now is not None
            and unit.links.revision is not None
            and self.revision_now > unit.links.revision
        ):
            found.add(Reason.UNIT_REVISED)
        # A cited unit that is gone counts as revised: its revision can no longer be the one kept (links:D036).
        if any(self.cited_now[name] not in {kept, UNREADABLE} for name, kept in unit.links.references.items()):
            found.add(Reason.CITED_UNIT_REVISED)
        return [reason for reason in Reason if reason in found]

    @property
    def revision_now(self) -> int | None:
        return None if self.own_now is None or self.own_now == UNREADABLE else unit_revision(self.own_now)


def unit_id(root: Path, path: str | None) -> str | None:
    # The id a unit's file holds: None when there is no such file, UNREADABLE when it holds none.
    found = root / path if path is not None else None
    if found is None or not found.is_file():
        return None
    try:
        data = json.loads(found.read_bytes())
    except ValueError:
        return UNREADABLE
    id_ = data.get("id") if isinstance(data, dict) else None
    return id_ if isinstance(id_, str) and ID.fullmatch(id_) else UNREADABLE


def followed(root: Path, kind: str, place: Place) -> Followed:
    # The lines the links file names, as the working tree has them now.
    file, start, end = place.key
    path = root / file
    content = lines_of(path.read_bytes()) if path.is_file() and not path.is_symlink() else []
    if end > len(content):
        return Followed(kind, place, PlaceState.LOST, None)
    changed = fingerprint(content[start - 1 : end]) != place.fingerprint
    return Followed(kind, place, PlaceState.CHANGED if changed else PlaceState.INTACT, place.key)


def verdict(root: Path, unit: Unit) -> Verdict:
    places = [followed(root, "anchor", place) for place in unit.links.anchors] + [
        followed(root, "proof", place) for place in unit.links.proofs
    ]
    cited = {name: unit_id(root, unit.cited_paths.get(name)) for name in unit.links.references}
    return Verdict(places, unit_id(root, unit.unit_path), cited)
