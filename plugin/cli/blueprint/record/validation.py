import re
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

from blueprint.outline import store as outlines
from blueprint.outline.model import Outline, place_name
from blueprint.record import store
from blueprint.record.coverage import Coverage, cover, misplaced_fix
from blueprint.record.model import SHORT_NAME, SHORT_NAME_SHAPE, SYSTEM, RecordFile, Status
from blueprint.record.tree import in_loop
from blueprint.tree import store as tree
from blueprint.unit.model import NUMBER_PATTERN
from blueprint.unit.store import Units, read_units, unit_numbers

UNIT_FILE_IN_ANY_CASE = re.compile(rf"({NUMBER_PATTERN})\.json", re.IGNORECASE)
AGAIN = "validate again after the repair"


class IssueKind(StrEnum):
    RECORD_FILE = "record_file"
    OUTLINE = "outline"
    UNIT_FILE = "unit_file"
    FILE_NAME = "file_name"
    COUNTER = "counter"
    REFERENCE = "reference"
    PLACE = "place"
    COVERAGE = "coverage"


@dataclass(frozen=True, kw_only=True)
class Issue:
    file: str | None = None
    unit: str | None = None
    kind: IssueKind
    problem: str
    fix: str

    def stored(self) -> dict[str, object]:
        return {name: value for name, value in asdict(self).items() if value is not None}


def parent_issues(root: Path, record: RecordFile) -> list[Issue]:
    if record.parent is None:
        return []
    known = tree.records(root)
    folders = known.get(record.parent, [])
    if not folders:
        problem = f"parent: there is no record named {record.parent!r}"
    else:
        # A name two records hold is a fault of those records, not of this one's parent.
        parent = store.read_record(folders[0]) if len(folders) == 1 else None
        # A parent whose own file is faulty is reported on the parent.
        if not isinstance(parent, RecordFile) or SYSTEM in parent.types:
            return []
        problem = f"parent: {record.parent!r} is not a record with the type {SYSTEM}"
    return [
        Issue(
            file=store.RECORD_FILE,
            kind=IssueKind.REFERENCE,
            problem=f"{problem}.",
            fix=f"Tell the user that parent in {store.RECORD_FILE} of {record.short_name} has to name a {SYSTEM} "
            f"record, or be left out. Records here: {', '.join(known)}.",
        )
    ]


def unit_file_issues(units: Units, short_name: str) -> list[Issue]:
    return [
        Issue(
            file=f"{number}.json",
            unit=number,
            kind=IssueKind.UNIT_FILE,
            problem=faulty.problems,
            fix=units.fix(short_name, number),
        )
        for number, faulty in units.faulty.items()
    ]


def file_name_issues(folder: Path) -> list[Issue]:
    found = []
    for path in sorted(folder.iterdir()):
        match = UNIT_FILE_IN_ANY_CASE.fullmatch(path.name)
        if match is None or not path.is_file():
            continue
        number = match[1].upper()
        if path.name == f"{number}.json":
            continue
        found.append(
            Issue(
                file=path.name,
                kind=IssueKind.FILE_NAME,
                problem=f"{path.name} differs from the unit file name {number}.json only in case: it is not listed "
                f"as a unit, and where the filesystem ignores case, a unit created as {number} overwrites it.",
                fix=f"Tell the user to rename it to {number}.json with `git mv`, or to remove it if it is no unit.",
            )
        )
    return found


def of_issues(units: Units, short_name: str) -> list[Issue]:
    found = []
    for number, unit in units.sound.items():
        if unit.of is None:
            continue
        if unit.of == number:
            problem = f"{number} cannot belong to itself"
        elif unit.of not in units.numbers:
            problem = f"the record has no unit {unit.of}"
        elif in_loop(number, units.sound):
            problem = f"{unit.of} leads back to {number}, so these units belong to each other in a circle"
        else:
            continue
        found.append(
            Issue(
                file=f"{number}.json",
                unit=number,
                kind=IssueKind.REFERENCE,
                problem=f"of: {problem}.",
                fix=f"Send all its fields, with of naming another unit or left out, "
                f"to `blueprint unit revise {short_name} --unit {number}`.",
            )
        )
    return found


def place_issues(coverage: Coverage, short_name: str) -> list[Issue]:
    return [
        Issue(
            file=f"{number}.json",
            unit=number,
            kind=IssueKind.PLACE,
            problem=item.problem.text,
            fix=misplaced_fix(short_name, number, item.problem, outline_faulty=False),
        )
        for number, item in coverage.misplaced.items()
    ]


def coverage_issues(coverage: Coverage, short_name: str) -> list[Issue]:
    return [
        Issue(
            kind=IssueKind.COVERAGE,
            problem=f"No unit covers {place_name(topic, section)}, which the record's types require.",
            fix=f"Add a unit there with `blueprint unit create {short_name} --kind <letter>`, or mark it not "
            f"applicable with `blueprint outline revise {short_name}`.",
        )
        for topic, section in coverage.missing()
    ]


def outline_issues(record: RecordFile, units: Units, folder: Path) -> list[Issue]:
    short_name = record.short_name
    outline = outlines.read_outline(folder, record.types)
    if not isinstance(outline, Outline):
        # Without the outline a unit may only seem misplaced and a place only seem uncovered (decision 95(a)).
        return [
            Issue(
                file=outlines.OUTLINE_FILE,
                kind=IssueKind.OUTLINE,
                problem=outline.problems,
                fix=f"{outlines.fix(short_name)} The units' places and the coverage were not checked; {AGAIN}.",
            )
        ]
    coverage = cover(outlines.places_of(outline, record.types), units.sound)
    found = place_issues(coverage, short_name)
    # A planned record may be incomplete (decision 53).
    return found + (coverage_issues(coverage, short_name) if record.status is Status.BUILT else [])


def record_issues(root: Path, folder: Path, present: list[str], units: Units) -> list[Issue]:
    record = store.read_record(folder)
    if not isinstance(record, RecordFile):
        return [
            Issue(
                file=store.RECORD_FILE,
                kind=IssueKind.RECORD_FILE,
                problem=record.problem,
                fix=f"{record.fix} The counters, parent, {outlines.OUTLINE_FILE}, the units' places and the coverage "
                f"were not checked; {AGAIN}.",
            )
        ]
    counters = [
        Issue(file=store.RECORD_FILE, kind=IssueKind.COUNTER, problem=fault.problem, fix=fault.fix)
        for fault in store.counter_faults(record, present, folder / store.RECORD_FILE)
    ]
    return counters + parent_issues(root, record) + outline_issues(record, units, folder)


def issues_of(root: Path, folder: Path) -> list[Issue]:
    # Every fault of the record as it stands on disk; the tree found the folder, so its record.json is a file.
    short_name = folder.name
    if not SHORT_NAME.fullmatch(short_name):
        return [
            Issue(
                kind=IssueKind.RECORD_FILE,
                problem=f"The folder {short_name!r} holds a {store.RECORD_FILE}, but its name is not a short name.",
                fix=f"Tell the user to rename the folder, and short_name in its {store.RECORD_FILE} with it: "
                f"a short name is {SHORT_NAME_SHAPE}. Nothing else in it was checked; {AGAIN}.",
            )
        ]
    # Listed before the record file is read, as when a record is loaded.
    present = unit_numbers(folder)
    units = read_units(folder, present)
    return [
        *record_issues(root, folder, present, units),
        *unit_file_issues(units, short_name),
        *file_name_issues(folder),
        *of_issues(units, short_name),
    ]
