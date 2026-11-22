import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from blueprint import record
from blueprint.args import Usage, parse
from blueprint.reply import ErrorCode, NextAction, RefusalError

PLUGIN_MANIFEST = Path(__file__).resolve().parents[2] / ".claude-plugin" / "plugin.json"

STATUS = Usage("blueprint status")
RECORD_SCHEMA = Usage("blueprint record schema")
RECORD_CREATE = Usage("blueprint record create, with the record as JSON on standard input")
RECORD_SHOW = Usage(
    "blueprint record show <short_name> [--unit <id>]...",
    positional="short_name",
    lists=frozenset({"unit"}),
)


@dataclass(frozen=True)
class Command:
    about: str
    run: Callable[[list[str]], dict[str, object]]


def version() -> str:
    return json.loads(PLUGIN_MANIFEST.read_text())["version"]


def status(args: list[str]) -> dict[str, object]:
    parse(args, STATUS)
    return {"version": version()}


def read_input() -> object:
    # A terminal would wait for typing that never comes; a closed standard input is None.
    text = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
    if not text.strip():
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            "Nothing was sent on standard input.",
            "Send the JSON on standard input. `blueprint record schema` returns its schema.",
        )
    try:
        return json.loads(text)
    except (ValueError, RecursionError):  # RecursionError: nested too deeply to read
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            "Standard input is not valid JSON.",
            "Send one JSON object. `blueprint record schema` returns its schema.",
        ) from None


def record_schema(args: list[str]) -> dict[str, object]:
    parse(args, RECORD_SCHEMA)
    return {"schema": record.NewRecord.model_json_schema()}


def record_create(args: list[str]) -> dict[str, object]:
    parse(args, RECORD_CREATE)
    try:
        new = record.NewRecord.model_validate(read_input())
    except ValidationError as error:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"The record was not created. {record.field_errors(error)}",
            "Fix every field named and send it again. `blueprint record schema` returns the schema.",
        ) from None
    root = record.repo_root()
    with record.file_errors_refused():
        created = record.create(root, new)
    return {
        "record": created.model_dump(mode="json"),
        "folder": str(record.record_folder(root, created.short_name)),
    }


def wanted_units(asked: list[str], present: list[str], folder: Path) -> list[str]:
    malformed = [unit for unit in asked if not record.UNIT_ID.fullmatch(unit)]
    if malformed:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"Not a unit id: {', '.join(malformed)}.",
            "A unit id is D, C or R and a number padded to three digits, such as D003.",
        )
    missing = [unit for unit in asked if unit not in present]
    if missing:
        raise RefusalError(
            ErrorCode.NOT_FOUND,
            f"The record in {folder} has no unit {', '.join(missing)}.",
            f"Its units: {', '.join(present) or 'none yet'}.",
        )
    return asked or present


def record_show(args: list[str]) -> dict[str, object]:
    parsed = parse(args, RECORD_SHOW)
    short_name = parsed.positional
    if not record.SHORT_NAME.fullmatch(short_name):
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"{short_name!r} is not a record's short name.",
            "A short name is at most 40 lowercase letters, digits and hyphens, starting with a letter.",
        )
    root = record.repo_root()
    folder = record.record_folder(root, short_name)
    with record.file_errors_refused():
        loaded = record.load(root, short_name)
        units = wanted_units(parsed.lists["unit"], record.unit_ids(folder), folder)
        return {
            "record": loaded.model_dump(mode="json"),
            "folder": str(folder),
            "units": {unit: record.read_json(folder / f"{unit}.json") for unit in units},
        }


COMMANDS: dict[str, Command] = {
    "status": Command("Show what can be done now.", status),
    "record schema": Command("Return the schema of the JSON that `record create` takes.", record_schema),
    "record create": Command("Create a record from JSON on standard input.", record_create),
    "record show": Command("Return a record: all its units, or the ones named with --unit.", record_show),
}


def next_actions() -> list[NextAction]:
    return [NextAction(f"blueprint {name}", command.about) for name, command in COMMANDS.items()]
