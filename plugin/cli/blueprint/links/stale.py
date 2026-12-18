from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

from blueprint.links import history
from blueprint.links.code import fingerprint, lines_of
from blueprint.links.history import Cache
from blueprint.links.model import LinksFile, Place
from blueprint.unit.model import unit_revision


class Kind(StrEnum):
    ANCHOR = "anchor"
    PROOF = "proof"


class PlaceState(StrEnum):
    # The states of a place that is not intact (links:D007).
    SHIFTED = "shifted"
    MOVED = "moved"
    CHANGED = "changed"
    LOST = "lost"


class Reason(StrEnum):
    # The closed list of why a unit is stale (links:D016).
    ANCHOR_CHANGED = "anchor_changed"
    ANCHOR_LOST = "anchor_lost"
    PROOF_CHANGED = "proof_changed"
    PROOF_LOST = "proof_lost"
    UNIT_REVISED = "unit_revised"
    CITED_UNIT_REVISED = "cited_unit_revised"


def content_of(root: Path, file: str) -> list[bytes] | None:
    path = root / file
    return lines_of(path.read_bytes()) if path.is_file() and not path.is_symlink() else None


def place_state(
    root: Path, cache: Cache, baseline: Callable[[], str | None], place: Place
) -> tuple[PlaceState, tuple[str, int, int] | None] | None:
    # What became of a place, and where it is now; None when its lines are where they were, as they were. Only a
    # place that is not is followed from its baseline (links:D006), so a unit whose code did not move asks git
    # nothing.
    file, start, end = place.key
    content = content_of(root, file)
    if content is not None and end <= len(content) and fingerprint(content[start - 1 : end]) == place.fingerprint:
        return None
    base = baseline()
    now_file, lines = file, (start, end)
    if base is not None and file in (changed := cache.changes(base)):
        now = changed[file]
        if now is None:
            return PlaceState.LOST, None
        now_file = now
        lines = history.follow(start, end, cache.hunks(base, file, now_file))
        content = content_of(root, now_file)
    if lines is None or content is None or lines[1] > len(content):
        return PlaceState.LOST, None
    if fingerprint(content[lines[0] - 1 : lines[1]]) != place.fingerprint:
        return PlaceState.CHANGED, (now_file, *lines)
    return (PlaceState.MOVED if now_file != file else PlaceState.SHIFTED), (now_file, *lines)


def stale_unit(
    root: Path,
    cache: Cache,
    baseline: Callable[[], str | None],
    name: str,
    kept: LinksFile,
    ids: dict[str, str],
    faulty: set[str],
) -> dict[str, object] | None:
    # The unit as the reply shows it when it is stale (links:D004, D033), else None. ids holds the id of every unit
    # whose file can be read; faulty names those whose file is there and cannot be.
    places = [
        {"kind": kind.value}
        | place.model_dump(exclude={"fingerprint"}, exclude_none=True)
        | {"state": found[0].value, "now": None if found[1] is None else dict(zip(("file", "start", "end"), found[1]))}
        for kind, kept_places in ((Kind.ANCHOR, kept.anchors), (Kind.PROOF, kept.proofs))
        for place in kept_places
        if (found := place_state(root, cache, baseline, place)) is not None
    ]
    reasons = {
        Reason(f"{place['kind']}_{place['state']}")
        for place in places
        if place["state"] in {PlaceState.CHANGED, PlaceState.LOST}
    }
    shown: dict[str, object] = {"unit": name, "state": kept.state.value}
    # Any other revision than the one kept counts, newer or older: the unit no longer reads as it was checked.
    now = ids.get(name)
    if now is not None and kept.revision is not None and unit_revision(now) != kept.revision:
        reasons.add(Reason.UNIT_REVISED)
        shown["revision"] = {"kept": kept.revision, "now": unit_revision(now)}
    # A cited unit that is gone counts as revised; one whose file cannot be read is faulty, not revised.
    cited = [
        {"unit": cited_name, "kept": was, "now": ids.get(cited_name)}
        for cited_name, was in sorted(kept.references.items())
        if cited_name not in faulty and ids.get(cited_name) != was
    ]
    if cited:
        reasons.add(Reason.CITED_UNIT_REVISED)
        shown["cited"] = cited
    if not reasons:
        return None
    return shown | {"reasons": [reason.value for reason in Reason if reason in reasons], "places": places}
