from dataclasses import dataclass, field
from pathlib import Path

from blueprint.cli.args import Usage, parse
from blueprint.cli.command import Command
from blueprint.cli.reply import Partial
from blueprint.links import history
from blueprint.links import store as links
from blueprint.links.history import Cache
from blueprint.links.model import LinksFile, UnitState
from blueprint.links.stale import UNREADABLE, PlaceState, Reason, Unit, made_stale_by, verdict
from blueprint.record import state as states
from blueprint.record import store as records
from blueprint.record.model import SYSTEM, RecordFile
from blueprint.shared import repo
from blueprint.tree import store as tree
from blueprint.tree.store import RECORDS_FOLDER
from blueprint.unit.store import Repair, by_hand_fix, read_units, revise_fix, unit_file, unit_numbers

CHECK = Usage("blueprint links check")


def is_component(folder: Path) -> bool:
    # A record whose file cannot be read is counted as a component, as its state is (record:state).
    record = records.read_record(folder, newer_refused=False)
    return not (isinstance(record, RecordFile) and SYSTEM in record.types)


def cited_paths(root: Path, found: dict[str, Path], names: list[str]) -> dict[str, str | None]:
    paths: dict[str, str | None] = {}
    for name in names:
        short_name, _, number = name.partition(":")
        folder = found.get(short_name)
        paths[name] = None if folder is None else unit_file(folder, number).relative_to(root).as_posix()
    return paths


def the_records(root: Path) -> dict[str, Path]:
    found = tree.records(root)
    for short_name, folders in found.items():
        if len(folders) > 1:
            # Refused as a command that takes the record refuses it: a unit's name would be ambiguous.
            tree.find(root, short_name)
    return {short_name: folders[0] for short_name, folders in found.items()}


@dataclass
class Found:
    # What the walk of the tree finds before any unit is checked.
    linked: list[tuple[str, Path, str, LinksFile]] = field(default_factory=list)
    planned: list[str] = field(default_factory=list)
    faulty_links: dict[str, object] = field(default_factory=dict)
    faulty: dict[str, object] = field(default_factory=dict)
    hints: set[str] = field(default_factory=set)


def walked(root: Path, found: dict[str, Path]) -> Found:
    result = Found()
    for short_name, folder in found.items():
        numbers = unit_numbers(folder)
        units = read_units(folder, numbers)
        # Every unit file counts, as any of them may be one a linked unit cites.
        for number, unit in units.faulty.items():
            repair = units.repair(number)
            result.faulty[f"{short_name}:{number}"] = {
                "file": unit_file(folder, number).relative_to(root).as_posix(),
                "problems": unit.problems,
                "repair": repair.value,
            }
            fix = revise_fix(short_name, number) if repair is Repair.REVISE else by_hand_fix(number)
            result.hints.add(f"A unit in `faulty` ({short_name}:{number}): {fix}")
        if not is_component(folder):
            continue
        sound, broken = links.of_units(folder, numbers)
        for number, problem in broken.items():
            result.faulty_links[f"{short_name}:{number}"] = {
                "file": links_path(root, folder, number),
                "problems": problem.problems,
            }
            result.hints.add(f"A unit in `faulty_links` ({short_name}:{number}): {links.link_fix(short_name, number)}")
        for number, unit_links in sound.items():
            if unit_links.state is UnitState.PLANNED:
                result.planned.append(f"{short_name}:{number}")
            else:
                result.linked.append((short_name, folder, number, unit_links))
    return result


def check(args: list[str]) -> dict[str, object] | Partial:
    parse(args, CHECK)
    root = repo.repo_root()
    with repo.file_errors_refused():
        found = the_records(root)
        history.check_full_history(root)
        walk = walked(root, found)
        paths = [links_path(root, folder, number) for _, folder, number, _ in walk.linked]
        baselines = history.last_written(root, paths)
        uncommitted = set(repo.uncommitted(root, [root / RECORDS_FOLDER]))
        cache = Cache(root)
        stale: list[dict[str, object]] = []
        stale_count = dict.fromkeys(found, 0)
        for (short_name, folder, number, unit_links), path in zip(walk.linked, paths, strict=True):
            unit = Unit(
                name=f"{short_name}:{number}",
                unit_path=unit_file(folder, number).relative_to(root).as_posix(),
                links=unit_links,
                baseline=None if path in uncommitted else baselines.get(path),
                cited_paths=cited_paths(root, found, sorted(unit_links.references)),
            )
            shown = stale_unit(cache, unit)
            if shown is not None:
                stale.append(shown)
                stale_count[short_name] += 1
        spread = {short_name: spread_of(folder, stale_count) for short_name, folder in found.items()}
    fields: dict[str, object] = {"stale": stale, "planned": walk.planned, "records": spread}
    cause = {key: value for key, value in (("faulty", walk.faulty), ("faulty_links", walk.faulty_links)) if value}
    if not cause:
        return fields
    # A unit whose links file cannot be read is not checked; one whose own file cannot be read is checked without
    # its revision; a cited one that cannot be read is not counted as revised.
    return Partial(fields | cause, " ".join(sorted(walk.hints)))


def links_path(root: Path, folder: Path, number: str) -> str:
    return links.links_file(folder, number).relative_to(root).as_posix()


def stale_unit(cache: Cache, unit: Unit) -> dict[str, object] | None:
    now = verdict(cache, unit, None)
    reasons = now.reasons(unit)
    if not reasons:
        return None
    commit = made_stale_by(cache, unit)
    shown: dict[str, object] = {
        "unit": unit.name,
        "state": unit.links.state.value,
        "reasons": [reason.value for reason in reasons],
        "places": [place.shown() for place in now.places if place.state is not PlaceState.INTACT],
    }
    if Reason.UNIT_REVISED in reasons:
        shown["revision"] = {"kept": unit.links.revision, "now": now.revision_now}
    if Reason.CITED_UNIT_REVISED in reasons:
        shown["cited"] = [
            {"unit": name, "kept": kept, "now": now.cited_now[name]}
            for name, kept in sorted(unit.links.references.items())
            if now.cited_now[name] not in {kept, UNREADABLE}
        ]
    # The commit that made it stale, or none when a change not committed yet did (links:D021).
    shown["since"] = None if commit is None else {"commit": commit.id, "subject": commit.subject}
    return shown


def spread_of(folder: Path, stale_count: dict[str, int]) -> dict[str, object]:
    # Each record's spread of states (links:D020): a system's comes from its components, as its state does, and a
    # record whose file cannot be read counts as a component.
    record = records.read_record(folder, newer_refused=False)
    stale = stale_count[folder.name]
    if isinstance(record, RecordFile):
        counted = states.state_of(folder, record)
        if SYSTEM in record.types:
            stale = sum(stale_count[found.name] for found in tree.records_under(folder) if is_component(found))
    else:
        counts = dict.fromkeys(UnitState, 0)
        for found in states.unit_states(folder):
            counts[found] += 1
        counted = states.State(states.computed(counts), counts)
    return counted.fields() | {"stale": stale}


COMMANDS = [
    Command(
        "links",
        "check",
        "Report every unit whose code, tests or cited units changed since it was linked, and why, with each "
        "record's spread of states.",
        check,
    )
]
