import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from blueprint.shared.described import DescribedEnum
from blueprint.unit.model import ID_PATTERN, NUMBER_PATTERN, Kind

# The units a links file is kept for (links:D013): a rejected approach is implemented by nothing.
LINKED_KINDS = frozenset({Kind.DECISION, Kind.CONSTRAINT})
LINKS_FOLDER = ".links"
LINKS_SUFFIX = ".links.json"
LINKS_FILE = re.compile(rf"({NUMBER_PATTERN})\.links\.json")
FINGERPRINT_PATTERN = r"^[0-9a-f]{16}$"
# A reference names the record always, as in auth:D003 (links:D012).
REFERENCE_PATTERN = rf"^[a-z][a-z0-9-]{{0,39}}:{NUMBER_PATTERN}$"


class UnitState(DescribedEnum):
    PLANNED = "planned", "No code is linked to the unit yet."
    IMPLEMENTED = "implemented", "Code and proofs are linked to the unit; no verifier has confirmed them."
    VERIFIED = "verified", "An independent verifier confirmed that the proofs prove the unit."


class Place(BaseModel):
    # An anchor or a proof: lines from 1, both ends included, and a path from the repository root (links:D015).
    model_config = ConfigDict(extra="forbid")

    file: Annotated[str, Field(min_length=1)]
    start: Annotated[int, Field(ge=1)]
    end: Annotated[int, Field(ge=1)]
    name: str | None = None
    fingerprint: Annotated[str, Field(pattern=FINGERPRINT_PATTERN)]

    @model_validator(mode="after")
    def in_order(self) -> "Place":
        if self.end < self.start:
            msg = "end comes before start"
            raise ValueError(msg)
        return self


class LinksFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: UnitState
    # The revision of the unit its code last matched, as a number: the file names no unit (links:D019).
    revision: Annotated[int, Field(ge=1)] | None
    anchors: list[Place]
    proofs: list[Place]
    # The revision of each unit the unit cites, as it was then (links:D012).
    references: dict[Annotated[str, Field(pattern=REFERENCE_PATTERN)], Annotated[str, Field(pattern=ID_PATTERN)]]

    @model_validator(mode="after")
    def planned_is_empty(self) -> "LinksFile":
        # A planned unit's file has every field, its lists empty and no revision (links:D018).
        if self.state is UnitState.PLANNED and (self.revision or self.anchors or self.proofs or self.references):
            msg = "a planned unit has no revision, anchors, proofs or references"
            raise ValueError(msg)
        return self

    def stored(self) -> dict[str, object]:
        # Keys in a fixed order and places sorted, so a rewrite changes only what changed (links:D019).
        def places(found: list[Place]) -> list[dict[str, object]]:
            ordered = sorted(found, key=lambda place: (place.file, place.start, place.end))
            return [place.model_dump(exclude_none=True) for place in ordered]

        return {
            "state": self.state.value,
            "revision": self.revision,
            "anchors": places(self.anchors),
            "proofs": places(self.proofs),
            "references": dict(sorted(self.references.items())),
        }


PLANNED = LinksFile(state=UnitState.PLANNED, revision=None, anchors=[], proofs=[], references={})
