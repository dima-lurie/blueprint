from pathlib import Path

from pydantic import ValidationError

from blueprint.cli.args import Usage, parse
from blueprint.cli.command import Command
from blueprint.cli.reply import ErrorCode, RefusalError, field_errors
from blueprint.cli.stdin import read_input
from blueprint.record import store
from blueprint.record.model import SHORT_NAME, SHORT_NAME_SHAPE, NewRecord
from blueprint.shared import repo
from blueprint.unit.model import UNIT_ID, UNIT_ID_SHAPE
from blueprint.unit.store import unit_ids

SCHEMA = Usage("blueprint record schema")
CREATE = Usage("blueprint record create, with the record as JSON on standard input")
SHOW = Usage("blueprint record show <short_name> [--unit <id>]...", positional="short_name", lists=frozenset({"unit"}))


def schema(args: list[str]) -> dict[str, object]:
    parse(args, SCHEMA)
    return {"schema": NewRecord.model_json_schema()}


def create(args: list[str]) -> dict[str, object]:
    parse(args, CREATE)
    try:
        new = NewRecord.model_validate(read_input(SCHEMA.text))
    except ValidationError as error:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"The record was not created. {field_errors(error)}",
            f"Fix every field named and send it again. `{SCHEMA.text}` returns the schema.",
        ) from None
    root = repo.repo_root()
    with repo.file_errors_refused():
        created = store.create(root, new)
    return {
        "record": created.model_dump(mode="json"),
        "folder": str(store.record_folder(root, created.short_name)),
    }


def wanted_units(asked: list[str], present: list[str], folder: Path) -> list[str]:
    malformed = [unit for unit in asked if not UNIT_ID.fullmatch(unit)]
    if malformed:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"Not a unit id: {', '.join(malformed)}.",
            f"A unit id is {UNIT_ID_SHAPE}.",
        )
    missing = [unit for unit in asked if unit not in present]
    if missing:
        raise RefusalError(
            ErrorCode.NOT_FOUND,
            f"The record in {folder} has no unit {', '.join(missing)}.",
            f"Its units: {', '.join(present) or 'none yet'}.",
        )
    return asked or present


def show(args: list[str]) -> dict[str, object]:
    parsed = parse(args, SHOW)
    short_name = parsed.positional
    if not SHORT_NAME.fullmatch(short_name):
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"{short_name!r} is not a record's short name.",
            f"A short name is {SHORT_NAME_SHAPE}.",
        )
    root = repo.repo_root()
    folder = store.record_folder(root, short_name)
    with repo.file_errors_refused():
        loaded = store.load(root, short_name)
        units = wanted_units(parsed.lists["unit"], unit_ids(folder), folder)
        return {
            "record": loaded.model_dump(mode="json"),
            "folder": str(folder),
            "units": {unit: repo.read_json(folder / f"{unit}.json") for unit in units},
        }


COMMANDS = [
    Command("record", "schema", "Return the schema of the JSON that `record create` takes.", schema),
    Command("record", "create", "Create a record from JSON on standard input.", create),
    Command("record", "show", "Return a record: all its units, or the ones named with --unit.", show),
]
