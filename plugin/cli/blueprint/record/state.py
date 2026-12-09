from dataclasses import dataclass
from pathlib import Path

from blueprint.record import store
from blueprint.record.model import SYSTEM, RecordFile
from blueprint.shared.described import DescribedEnum
from blueprint.tree import store as tree
from blueprint.unit.model import Kind
from blueprint.unit.store import unit_numbers

# The units a links file is kept for (links:D001): a rejected approach is implemented by nothing.
IMPLEMENTED_KINDS = frozenset({Kind.DECISION, Kind.CONSTRAINT})


class UnitState(DescribedEnum):
    PLANNED = "planned", "No code is linked to the unit yet."
    IMPLEMENTED = "implemented", "Code and proofs are linked to the unit; no verifier has confirmed them."
    VERIFIED = "verified", "An independent verifier confirmed that the proofs prove the unit."


class RecordState(DescribedEnum):
    PLANNED = "planned", "Every unit is planned; the record may be incomplete, and validate reports no coverage issue."
    PARTLY_BUILT = "partly_built", "Some units are implemented or verified, and some are not."
    BUILT = "built", "Every unit is verified."

    @property
    def heading(self) -> str:
        return self.value.replace("_", " ")


@dataclass(frozen=True)
class State:
    state: RecordState
    units: dict[UnitState, int]

    def fields(self) -> dict[str, object]:
        return {"state": self.state.value, "unit_states": {state.value: count for state, count in self.units.items()}}


def unit_states(folder: Path) -> list[UnitState]:
    # A unit is planned until its links file says otherwise; the links files are not written yet (#315).
    return [UnitState.PLANNED for number in unit_numbers(folder) if number[0] in IMPLEMENTED_KINDS]


def is_system(folder: Path) -> bool:
    # A record whose file cannot be read is counted as a component: validate reports the file.
    record = store.read_record(folder, newer_refused=False)
    return isinstance(record, RecordFile) and SYSTEM in record.types


def state_of(folder: Path, record: RecordFile) -> State:
    # A system's own units constrain the components beneath it and no code implements them (D018); its state
    # comes from theirs (D023), so one empty component keeps it from being built.
    if SYSTEM in record.types:
        components = [found for found in tree.records_under(folder) if not is_system(found)]
    else:
        components = [folder]
    counts = dict.fromkeys(UnitState, 0)
    states = []
    for component in components:
        own = dict.fromkeys(UnitState, 0)
        for state in unit_states(component):
            own[state] += 1
            counts[state] += 1
        states.append(computed(own))
    return State(combined(states), counts)


def computed(counts: dict[UnitState, int]) -> RecordState:
    # Declared unproven counts as verified (D023) once the links files can say it (#315).
    if counts[UnitState.IMPLEMENTED] + counts[UnitState.VERIFIED] == 0:
        return RecordState.PLANNED
    if counts[UnitState.VERIFIED] == sum(counts.values()):
        return RecordState.BUILT
    return RecordState.PARTLY_BUILT


def combined(states: list[RecordState]) -> RecordState:
    if all(state is RecordState.PLANNED for state in states):
        return RecordState.PLANNED
    if all(state is RecordState.BUILT for state in states):
        return RecordState.BUILT
    return RecordState.PARTLY_BUILT
