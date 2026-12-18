from pathlib import Path

from blueprint.cli.args import Usage, parse
from blueprint.cli.command import Command
from blueprint.cli.reply import Partial
from blueprint.links import history
from blueprint.links import store as links
from blueprint.links.history import Cache
from blueprint.links.model import LINKS_FOLDER, LINKS_SUFFIX, UnitState
from blueprint.links.stale import PlaceState, Reason, Unit, made_stale_by, verdict
from blueprint.record import state as states
from blueprint.record import store as records
from blueprint.record.model import SYSTEM, RecordFile
from blueprint.shared import repo
from blueprint.tree import store as tree
from blueprint.tree.store import RECORDS_FOLDER
from blueprint.unit.store import unit_file, unit_numbers

CHECK = Usage("blueprint links check")
# Every links file of the tree, wherever its record sits (links:D009).
LINKS_FILES = f":(glob){RECORDS_FOLDER}/**/{LINKS_FOLDER}/*{LINKS_SUFFIX}"


def is_component(folder: Path) -> bool:
    # A record whose file cannot be read is counted as a component, as its state is (record:state).
    record = records.read_record(folder, newer_refused=False)
    return not (isinstance(record, RecordFile) and SYSTEM in record.types)


def cited_paths(root: Path, found: dict[str, list[Path]], names: list[str]) -> dict[str, str | None]:
    paths: dict[str, str | None] = {}
    for name in names:
        short_name, _, number = name.partition(":")
        folders = found.get(short_name, [])
        paths[name] = unit_file(folders[0], number).relative_to(root).as_posix() if len(folders) == 1 else None
    return paths


def check(args: list[str]) -> dict[str, object] | Partial:
    parse(args, CHECK)
    root = repo.repo_root()
    with repo.file_errors_refused():
        found = tree.records(root)
        for short_name, folders in found.items():
            if len(folders) > 1:
                # Refused as a command that takes the record refuses it: a unit's name would be ambiguous.
                tree.find(root, short_name)
        history.check_full_history(root)
        baselines = history.last_written(root, LINKS_FILES)
        uncommitted = set(repo.uncommitted(root, [root / RECORDS_FOLDER]))
        cache = Cache(root)
        stale: list[dict[str, object]] = []
        planned: list[str] = []
        faulty: dict[str, object] = {}
        stale_count: dict[str, int] = {}
        for short_name, (folder,) in found.items():
            stale_count[short_name] = 0
            if not is_component(folder):
                continue
            sound, broken = links.of_units(folder, unit_numbers(folder))
            for number, problem in broken.items():
                faulty[f"{short_name}:{number}"] = {
                    "file": links_path(root, folder, number),
                    "problems": problem.problems,
                }
            for number, unit_links in sound.items():
                name = f"{short_name}:{number}"
                if unit_links.state is UnitState.PLANNED:
                    planned.append(name)
                    continue
                path = links_path(root, folder, number)
                unit = Unit(
                    name=name,
                    unit_path=unit_file(folder, number).relative_to(root).as_posix(),
                    links=unit_links,
                    baseline=None if path in uncommitted else baselines.get(path),
                    cited_paths=cited_paths(root, found, sorted(unit_links.references)),
                )
                shown = stale_unit(cache, unit)
                if shown is not None:
                    stale.append(shown)
                    stale_count[short_name] += 1
        spread = {short_name: spread_of(folder, stale_count) for short_name, (folder,) in found.items()}
    fields: dict[str, object] = {"stale": stale, "planned": planned, "records": spread}
    if not faulty:
        return fields
    return Partial(
        fields | {"faulty_links": faulty},
        "A unit in `faulty_links` was not checked, as its links file cannot be read: "
        f"{links.link_fix('<short_name>', '<number>')}",
    )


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
            if now.cited_now[name] != kept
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
