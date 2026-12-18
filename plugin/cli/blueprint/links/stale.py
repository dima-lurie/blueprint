import json
import re
from dataclasses import dataclass

from blueprint.links import history
from blueprint.links.code import fingerprint, lines_of
from blueprint.links.history import Cache, Commit
from blueprint.links.model import LinksFile, Place
from blueprint.shared.described import DescribedEnum
from blueprint.unit.model import ID_PATTERN, unit_revision

ID = re.compile(ID_PATTERN)


class PlaceState(DescribedEnum):
    INTACT = "intact", "The lines are where they were, as they were."
    SHIFTED = "shifted", "The lines are as they were, at other line numbers of the same file."
    MOVED = "moved", "The lines are as they were, in the file under its new name."
    CHANGED = "changed", "The lines were edited: their fingerprint differs."
    LOST = "lost", "The lines cannot be found: their file was deleted, or they were removed or moved elsewhere."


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
    # The commit that last wrote its links file, or None when the working tree has it as git does not (links:D008).
    baseline: str | None
    # Where each unit it cites keeps its file, from the repository root, or None for one no record holds.
    cited_paths: dict[str, str | None]


@dataclass(frozen=True)
class Verdict:
    places: list[Followed]
    revision_now: int | None
    cited_now: dict[str, str | None]

    def reasons(self, unit: Unit) -> list[Reason]:
        found = {REASONS[place.kind, place.state] for place in self.places if (place.kind, place.state) in REASONS}
        if (
            self.revision_now is not None
            and unit.links.revision is not None
            and self.revision_now > unit.links.revision
        ):
            found.add(Reason.UNIT_REVISED)
        if any(self.cited_now[name] != kept for name, kept in unit.links.references.items()):
            found.add(Reason.CITED_UNIT_REVISED)
        return [reason for reason in Reason if reason in found]


def unit_id(cache: Cache, target: str | None, path: str | None) -> str | None:
    # The id a unit's file holds in the target, or None when there is none to read.
    data = cache.read(target, path) if path is not None else None
    if data is None:
        return None
    try:
        found = json.loads(data)
    except ValueError:
        return None
    id_ = found.get("id") if isinstance(found, dict) else None
    return id_ if isinstance(id_, str) and ID.fullmatch(id_) else None


def followed(cache: Cache, unit: Unit, target: str | None, kind: str, place: Place) -> Followed:
    file, start, end = place.key
    now_file, lines = file, (start, end)
    if unit.baseline is not None:
        change = cache.changes(unit.baseline, target).get(file)
        if change is not None:
            if change.now is None:
                return Followed(kind, place, PlaceState.LOST, None)
            now_file = change.now
            moved = history.follow(start, end, cache.hunks(unit.baseline, target, file, now_file))
            if moved is None:
                return Followed(kind, place, PlaceState.LOST, None)
            lines = moved
    data = cache.read(target, now_file)
    content = [] if data is None else lines_of(data)
    if lines[1] > len(content):
        return Followed(kind, place, PlaceState.LOST, None)
    if fingerprint(content[lines[0] - 1 : lines[1]]) != place.fingerprint:
        state = PlaceState.CHANGED
    elif now_file != file:
        state = PlaceState.MOVED
    elif lines != (start, end):
        state = PlaceState.SHIFTED
    else:
        state = PlaceState.INTACT
    return Followed(kind, place, state, (now_file, *lines))


def verdict(cache: Cache, unit: Unit, target: str | None) -> Verdict:
    # The unit as the commit target, or for None the working tree, has it.
    places = [followed(cache, unit, target, "anchor", place) for place in unit.links.anchors] + [
        followed(cache, unit, target, "proof", place) for place in unit.links.proofs
    ]
    own = unit_id(cache, target, unit.unit_path)
    cited = {name: unit_id(cache, target, unit.cited_paths.get(name)) for name in unit.links.references}
    return Verdict(places, None if own is None else unit_revision(own), cited)


def made_stale_by(cache: Cache, unit: Unit) -> Commit | None:
    # The first commit since the baseline after which the unit is stale, or None when only a change not committed
    # yet makes it so (links:D021).
    if unit.baseline is None or not verdict(cache, unit, "HEAD").reasons(unit):
        return None
    paths = sorted(
        {place.file for place in [*unit.links.anchors, *unit.links.proofs]}
        | {
            change.now
            for place in [*unit.links.anchors, *unit.links.proofs]
            if (change := cache.changes(unit.baseline, "HEAD").get(place.file)) and change.now
        }
        | {unit.unit_path}
        | {path for path in unit.cited_paths.values() if path}
    )
    # The baseline comes first: code changed before its links file was committed shows there. The commits that
    # touch none of the paths are tried last, for a change git does not tie to them, such as a file copied in.
    touching = history.commits_between(cache.root, unit.baseline, paths)
    rest = [commit for commit in history.commits_between(cache.root, unit.baseline, []) if commit not in touching]
    for commit in [unit.baseline, *touching, *rest]:
        if verdict(cache, unit, commit).reasons(unit):
            return history.described(cache.root, commit)
    return history.described(cache.root, "HEAD")
