import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from blueprint.cli.reply import ErrorCode, RefusalError, field_errors
from blueprint.record.model import SCHEMA_VERSION, SHORT_NAME, SHORT_NAME_SHAPE, SYSTEM, NewRecord, RecordFile
from blueprint.shared import repo
from blueprint.unit.model import Kind
from blueprint.unit.store import unit_numbers

RECORDS_FOLDER = "blueprint"
RECORD_FILE = "record.json"


def record_folder(root: Path, short_name: str) -> Path:
    return root / RECORDS_FOLDER / short_name


def check_short_name(short_name: str) -> None:
    if not SHORT_NAME.fullmatch(short_name):
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"{short_name!r} is not a record's short name.",
            f"A short name is {SHORT_NAME_SHAPE}.",
        )


def existing_records(root: Path) -> list[str]:
    return sorted(path.parent.name for path in (root / RECORDS_FOLDER).glob(f"*/{RECORD_FILE}") if path.is_file())


@dataclass(frozen=True)
class Fault:
    code: ErrorCode
    problem: str
    fix: str

    def refusal(self) -> RefusalError:
        return RefusalError(self.code, self.problem, self.fix)


def counter_faults(record: RecordFile, ids: list[str], where: Path) -> list[Fault]:
    found = []
    for kind in Kind:
        highest = max((int(unit[1:]) for unit in ids if unit[0] == kind), default=0)
        if highest >= record.next_number[kind]:
            found.append(
                Fault(
                    ErrorCode.CONFLICT,
                    f"{where} gives {record.next_number[kind]} as the next {kind.value} number, but unit "
                    f"{kind.value}{highest:03} exists, so a number would be handed out twice.",
                    f"Tell the user that {where} was changed outside Blueprint: "
                    f"next_number.{kind.value} has to be {highest + 1}.",
                )
            )
    return found


def check_version(raw: object, where: Path) -> None:
    version = raw.get("schema_version") if isinstance(raw, dict) else None
    if isinstance(version, int) and version > SCHEMA_VERSION:
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            f"{where} has schema version {version}; this Blueprint reads up to version {SCHEMA_VERSION}.",
            "Tell the user to update the Blueprint plugin.",
        )


def check_exists(root: Path, short_name: str) -> None:
    if not (record_folder(root, short_name) / RECORD_FILE).is_file():
        known = ", ".join(existing_records(root)) or "none yet"
        raise RefusalError(
            ErrorCode.NOT_FOUND,
            f"There is no record named {short_name!r} in {root / RECORDS_FOLDER}.",
            f"Records here: {known}. `blueprint record create` makes one.",
        )


def read_record(folder: Path) -> RecordFile | Fault:
    # What the file holds, or the first thing wrong with it. A file from a newer Blueprint is refused, not judged.
    path = folder / RECORD_FILE
    data = path.read_bytes()
    try:
        # Decoded here, not by the JSON reader: a record file is UTF-8, and the reader would also take UTF-16 or a BOM.
        raw = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):  # not JSON, not UTF-8 text, or nested too deeply to read
        return Fault(
            ErrorCode.INVALID_INPUT,
            f"{path} is not valid JSON.",
            f"Tell the user that {path} was changed outside Blueprint and has to be repaired by hand.",
        )
    check_version(raw, path)
    try:
        # Strict, from the text: true is not a counter and "3" is not a number, as the PR check will also hold.
        record = RecordFile.model_validate_json(data, strict=True)
    except ValidationError as error:
        return Fault(
            ErrorCode.INVALID_INPUT,
            f"{path} is not a valid record file.",
            f"Tell the user that {path} was changed outside Blueprint. To fix in it: {field_errors(error)}",
        )
    if record.short_name != folder.name:
        return Fault(
            ErrorCode.INVALID_INPUT,
            f"{path} names the record {record.short_name!r}, but its folder is {folder.name!r}.",
            f"Tell the user that short_name in {path} has to be {folder.name!r}, the folder's name.",
        )
    return record


def load(root: Path, short_name: str) -> RecordFile:
    check_exists(root, short_name)
    folder = record_folder(root, short_name)
    # Listed before the record file is read: a unit's counter is saved before its file is written,
    # so a unit created meanwhile can never be seen with the counter from before it.
    present = unit_numbers(folder)
    record = read_record(folder)
    if isinstance(record, Fault):
        raise record.refusal()
    for fault in counter_faults(record, present, folder / RECORD_FILE):
        raise fault.refusal()
    return record


def check_parent(root: Path, new: NewRecord) -> None:
    if new.parent is not None and SYSTEM not in load(root, new.parent).types:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"The record was not created. parent: {new.parent!r} is not a record with the type {SYSTEM}.",
            f"Only a {SYSTEM} record has components. Name a {SYSTEM} record as the parent, or leave parent out.",
        )


def create(root: Path, new: NewRecord) -> RecordFile:
    folder = record_folder(root, new.short_name)
    record = RecordFile(
        **new.model_dump(),
        schema_version=SCHEMA_VERSION,
        next_number=dict.fromkeys(Kind, 1),
    )
    with repo.locked(root):
        if (folder / RECORD_FILE).is_file():
            raise RefusalError(
                ErrorCode.CONFLICT,
                f"A record named {new.short_name!r} already exists in {folder}.",
                f"`blueprint record show {new.short_name}` returns it. A new record needs another short_name.",
            )
        check_parent(root, new)
        folder.mkdir(parents=True, exist_ok=True)
        repo.write_json(folder / RECORD_FILE, record.model_dump(mode="json"))
    return record


def take_number(folder: Path, record: RecordFile, kind: Kind) -> int:
    # The caller holds the lock of the folder and loaded the record inside it, so no other process
    # reads the same counter before it is saved; the lock is not taken here, since it does not nest.
    number = record.next_number[kind]
    counters = record.next_number | {kind: number + 1}
    # Saved before the number is used, so a number that was handed out is never handed out again.
    repo.write_json(folder / RECORD_FILE, record.model_dump(mode="json") | {"next_number": counters})
    return number
