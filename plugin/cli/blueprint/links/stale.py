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


def unit_id(cache: Cache, target: str | None, path: str | None) -> str | None:
    # The id a unit's file holds in the target: None when there is no such file, UNREADABLE when it holds none.
    data = cache.read(target, path) if path is not None else None
    if data is None:
        return None
    try:
        found = json.loads(data)
    except ValueError:
        return UNREADABLE
    id_ = found.get("id") if isinstance(found, dict) else None
    return id_ if isinstance(id_, str) and ID.fullmatch(id_) else UNREADABLE


def from_base(cache: Cache, base: str, target: str | None, file: str, now_file: str) -> dict[int, int]:
    # For each line of file at base, where it is in now_file in the target (links:D006). In the working tree, blame
    # reads the file under the name HEAD gives it, with the working tree's contents.
    if target is not None:
        return cache.from_base(base, target, now_file, None)
    at_head = cache.changes(base, "HEAD").get(file)
    path = file if at_head is None else at_head.now
    return {} if path is None else cache.from_base(base, None, path, now_file)


def moved_range(moved: dict[int, int], start: int, end: int, length: int) -> tuple[int, int] | None:
    # Where lines start to end are now, in a file of length lines, given where each line git still finds is. An end
    # git no longer finds stretches to the line next to the nearest one it finds, so lines edited at the edge are
    # taken in; lines added just outside an end it finds are not. None when nothing is left between the two.
    before = max((now for line, now in moved.items() if line < start), default=0)
    after = min((now for line, now in moved.items() if line > end), default=length + 1)
    new_start = moved.get(start, before + 1)
    new_end = moved.get(end, after - 1)
    return (new_start, new_end) if new_end >= new_start else None


def followed(cache: Cache, unit: Unit, target: str | None, kind: str, place: Place) -> Followed:
    file, start, end = place.key
    now_file = file
    change = None if unit.baseline is None else cache.changes(unit.baseline, target).get(file)
    if change is not None:
        if change.now is None:
            return Followed(kind, place, PlaceState.LOST, None)
        now_file = change.now
    data = cache.read(target, now_file)
    content = [] if data is None else lines_of(data)
    lines: tuple[int, int] | None = (start, end)
    if change is not None and unit.baseline is not None:
        moved = from_base(cache, unit.baseline, target, file, now_file)
        lines = moved_range(moved, start, end, len(content))
    if lines is None or lines[1] > len(content):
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
    cited = {name: unit_id(cache, target, unit.cited_paths.get(name)) for name in unit.links.references}
    return Verdict(places, unit_id(cache, target, unit.unit_path), cited)


def made_stale_by(cache: Cache, unit: Unit) -> Commit | None:
    # The commit after which the unit has been stale ever since, or None when only a change not committed yet makes
    # it so (links:D021). A unit that went stale, was mended and went stale again is named by the second commit.
    if unit.baseline is None or not verdict(cache, unit, "HEAD").reasons(unit):
        return None
    places = [*unit.links.anchors, *unit.links.proofs]
    at_head = cache.changes(unit.baseline, "HEAD")
    paths = {place.file for place in places} | {change.now for place in places if (change := at_head.get(place.file))}
    paths |= {unit.unit_path} | set(unit.cited_paths.values())
    # Only a commit that touches one of the paths can change the verdict; HEAD closes the walk. The baseline comes
    # first: code changed before its links file was committed shows there.
    touching = history.commits_between(cache.root, unit.baseline, sorted(path for path in paths if path))
    since: str | None = None
    for commit in dict.fromkeys([unit.baseline, *touching, history.described(cache.root, "HEAD").id]):
        stale = bool(verdict(cache, unit, commit).reasons(unit))
        since = (since or commit) if stale else None
    return history.described(cache.root, since or "HEAD")
