from collections import Counter
from enum import StrEnum
from pathlib import Path

from pydantic import ValidationError

from blueprint.cli.args import Usage, parse
from blueprint.cli.command import Command
from blueprint.cli.reply import ErrorCode, Partial, RefusalError, field_errors
from blueprint.cli.stdin import read_input
from blueprint.outline import store as outlines
from blueprint.record import store
from blueprint.record.coverage import cover
from blueprint.record.faults import answered
from blueprint.record.model import NewRecord
from blueprint.record.text import flat_text, outline_text
from blueprint.record.validation import issues_of
from blueprint.shared import repo
from blueprint.topics.model import TYPES, TypeName
from blueprint.unit.store import Faulty, Units, check_numbers, read_units, unit_numbers

SCHEMA_COMMAND = "blueprint record schema"
SCHEMA = Usage(f"{SCHEMA_COMMAND} [--type <name>]...", lists=frozenset({"type"}))
CREATE = Usage("blueprint record create, with the record as JSON on standard input")


class Format(StrEnum):
    JSON = "json"
    TEXT = "text"


SHOW = Usage(
    f"blueprint record show <short_name> [--unit <number>]... [--format {'|'.join(Format)}]",
    positional="short_name",
    lists=frozenset({"unit"}),
    singles=frozenset({"format"}),
)
VALIDATE = Usage(
    "blueprint record validate [<short_name>]",
    positional="short_name",
    positional_optional=True,
)


def chosen_types(given: list[str]) -> list[TypeName]:
    unknown = [name for name in given if name not in set(TypeName)]
    if unknown:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"Not a type: {', '.join(repr(name) for name in unknown)}.",
            f"Name types with --type, one flag each. {TypeName.described()}",
        )
    return [TypeName(name) for name in dict.fromkeys(given)]


def schema(args: list[str]) -> dict[str, object]:
    named = chosen_types(parse(args, SCHEMA).lists["type"])
    types = {name.value: TYPES[name].detail() if name in named else {"description": name.about} for name in TypeName}
    reply: dict[str, object] = {"schema": NewRecord.model_json_schema(), "types": types}
    if not named:
        reply["detail"] = (
            f"`{SCHEMA_COMMAND} --type <name>` returns a type's topics and required sections; "
            "repeat --type for several."
        )
    return reply


def create(args: list[str]) -> dict[str, object]:
    parse(args, CREATE)
    try:
        new = NewRecord.model_validate(read_input(SCHEMA_COMMAND))
    except ValidationError as error:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"The record was not created. {field_errors(error)}",
            f"Fix every field named and send it again. `{SCHEMA_COMMAND}` returns the schema.",
        ) from None
    root = repo.repo_root()
    with repo.file_errors_refused():
        created = store.create(root, new)
    return {
        "record": created.model_dump(mode="json"),
        "folder": str(store.record_folder(root, created.short_name)),
    }


def wanted_units(asked: list[str], present: list[str], folder: Path) -> list[str]:
    check_numbers(asked)
    missing = [unit for unit in asked if unit not in present]
    if missing:
        raise RefusalError(
            ErrorCode.NOT_FOUND,
            f"The record in {folder} has no unit {', '.join(missing)}.",
            f"Its units: {', '.join(present) or 'none yet'}.",
        )
    return list(dict.fromkeys(asked)) or present


def chosen_format(given: str) -> Format:
    if given not in set(Format):
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"{given!r} is not a format.",
            f"Name one of: {', '.join(Format)}. Without --format, a record is returned as {Format.JSON}.",
        )
    return Format(given)


def show(args: list[str]) -> dict[str, object] | Partial:
    parsed = parse(args, SHOW)
    short_name = parsed.positional
    store.check_short_name(short_name)
    shape = chosen_format(parsed.singles.get("format", Format.JSON))
    flat = bool(parsed.lists["unit"])
    root = repo.repo_root()
    folder = store.record_folder(root, short_name)
    with repo.file_errors_refused():
        loaded = store.load(root, short_name)
        present = unit_numbers(folder)
        asked = wanted_units(parsed.lists["unit"], present, folder)
        # Coverage counts every unit of the record, also when --unit narrows the units returned.
        every = read_units(folder, present)
        outline = outlines.read_outline(folder, loaded.types)
    units = Units(
        {number: every.sound[number] for number in asked if number in every.sound},
        {number: every.faulty[number] for number in asked if number in every.faulty},
    )
    coverage = cover(outlines.places_of(outline, loaded.types), every.sound)
    shown: dict[str, object] = {"record": loaded.model_dump(mode="json"), "folder": str(folder)}
    shown |= coverage.misplaced_fields(short_name, isinstance(outline, Faulty))
    if shape is Format.TEXT:
        faulty = list(units.faulty)
        shown["text"] = (
            flat_text(loaded, units.sound, faulty)
            if flat
            else outline_text(loaded, coverage, faulty, outline_faulty=isinstance(outline, Faulty))
        )
    else:
        shown |= {"units": {number: unit.stored() for number, unit in units.sound.items()}} | coverage.outline_fields()
    # Every faulty unit is named, since the coverage leaves it out also when --unit narrows the units returned.
    # What a file holds can be large, so it is returned only for a unit asked for by name; the outline is small.
    return answered(
        shown,
        short_name,
        every,
        outline,
        content_of=frozenset(units.faulty) if flat else frozenset(),
        outline_content=True,
    )


def validate_all(root: Path) -> dict[str, object]:
    # Only what is broken, and only how much of what kind: the detail is asked for one record at a time.
    names = store.existing_records(root)
    invalid: dict[str, object] = {}
    for name in names:
        found = issues_of(root, name)
        if found:
            invalid[name] = {"issues": len(found), "kinds": dict(Counter(issue.kind.value for issue in found))}
    return {
        "valid": not invalid,
        "checked": len(names),
        "invalid": invalid,
        "detail": "`blueprint record validate <short_name>` returns a record's issues, each with its fix.",
    }


def validate(args: list[str]) -> dict[str, object]:
    short_name = parse(args, VALIDATE).positional
    if short_name:
        store.check_short_name(short_name)
    root = repo.repo_root()
    with repo.file_errors_refused():
        if not short_name:
            return validate_all(root)
        store.check_exists(root, short_name)
        found = issues_of(root, short_name)
    return {
        "folder": str(store.record_folder(root, short_name)),
        "valid": not found,
        "issues": [issue.stored() for issue in found],
    }


COMMANDS = [
    Command(
        "record",
        "schema",
        "Return the schema of the JSON that `record create` takes and the types; --type adds a type's topics.",
        schema,
    ),
    Command("record", "create", "Create a record from JSON on standard input.", create),
    Command(
        "record", "show", "Return a record: all its units, or the ones named with --unit, as JSON or as text.", show
    ),
    Command(
        "record",
        "validate",
        "Check a record as it stands on disk and return its issues; without a name, every record as a summary.",
        validate,
    ),
]
