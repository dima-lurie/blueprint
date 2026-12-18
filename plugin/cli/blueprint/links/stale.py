from enum import StrEnum
from pathlib import Path

from blueprint.links.code import fingerprint, lines_of
from blueprint.links.model import LinksFile, Place
from blueprint.unit.model import unit_revision


class Kind(StrEnum):
    ANCHOR = "anchor"
    PROOF = "proof"


class PlaceState(StrEnum):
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


def place_state(root: Path, place: Place) -> PlaceState | None:
    # The lines the links file names, as the working tree has them now: None when they are as they were.
    path = root / place.file
    content = lines_of(path.read_bytes()) if path.is_file() and not path.is_symlink() else []
    if place.end > len(content):
        return PlaceState.LOST
    return None if fingerprint(content[place.start - 1 : place.end]) == place.fingerprint else PlaceState.CHANGED


def stale_unit(
    root: Path, name: str, kept: LinksFile, ids: dict[str, str], faulty: set[str]
) -> dict[str, object] | None:
    # The unit as the reply shows it when it is stale (links:D004, D033), else None. ids holds the id of every unit
    # whose file can be read; faulty names those whose file is there and cannot be.
    places = [
        {"kind": kind.value} | place.model_dump(exclude={"fingerprint"}, exclude_none=True) | {"state": state.value}
        for kind, found in ((Kind.ANCHOR, kept.anchors), (Kind.PROOF, kept.proofs))
        for place in found
        if (state := place_state(root, place)) is not None
    ]
    reasons = {Reason(f"{place['kind']}_{place['state']}") for place in places}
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
