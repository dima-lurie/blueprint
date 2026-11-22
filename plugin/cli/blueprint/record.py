import fcntl
import json
import os
import re
from collections.abc import Generator
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError, ValidationInfo, field_validator

from blueprint.reply import ErrorCode, RefusalError

RECORDS_FOLDER = "blueprint"
RECORD_FILE = "record.json"
SCHEMA_VERSION = 1
# One pattern for every place a short name is taken, and it bounds the length: the name becomes a folder.
SHORT_NAME_PATTERN = r"^[a-z][a-z0-9-]{0,39}$"
SHORT_NAME = re.compile(SHORT_NAME_PATTERN)
# One spelling for each number: D001 and D0001 would otherwise be two files for one unit.
UNIT_ID = re.compile(r"[DCR](?:[0-9]{3}|[1-9][0-9]{3,})")
SYSTEM = "system"

ShortName = Annotated[str, Field(pattern=SHORT_NAME_PATTERN)]


class Status(StrEnum):
    PLANNED = "planned"
    BUILT = "built"


class Kind(StrEnum):
    DECISION = "D"
    CONSTRAINT = "C"
    REJECTED = "R"


class NewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80, description="The record's title, as a person would say it.")
    short_name: ShortName = Field(
        description="Lowercase letters, digits and hyphens. Names the record's folder and prefixes "
        "a reference to one of its units from outside the record, as in auth:D003.",
    )
    types: list[ShortName] = Field(
        min_length=1,
        description="The record's types. Its required topics are those of all its types together.",
    )
    status: Status = Field(
        default=Status.PLANNED,
        description="planned: no code yet, and the record may be incomplete. built: the record has code.",
    )
    parent: ShortName | None = Field(
        default=None,
        description="The short name of the system record this record is a component of.",
    )
    components: list[ShortName] = Field(
        default=[],
        description="Only for a record with the type system: the short names of its components. "
        "A component may have no record yet.",
    )

    @field_validator("name")
    @classmethod
    def readable(cls, value: str) -> str:
        if not value.strip() or not value.isprintable():
            msg = "a name is visible text on one line"
            raise ValueError(msg)
        return value

    @field_validator("types", "components")
    @classmethod
    def no_repeats(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            msg = "a name is listed twice"
            raise ValueError(msg)
        return value

    @field_validator("parent")
    @classmethod
    def parent_is_another_record(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is not None and value == info.data.get("short_name"):
            msg = "a record cannot be its own parent"
            raise ValueError(msg)
        return value

    @field_validator("components")
    @classmethod
    def only_a_system_has_components(cls, value: list[str], info: ValidationInfo) -> list[str]:
        # "types" is absent when it failed its own check; its error is the one to report then.
        if value and SYSTEM not in info.data.get("types", [SYSTEM]):
            msg = f"only a record with the type {SYSTEM} has components"
            raise ValueError(msg)
        if info.data.get("short_name") in value:
            msg = "a record cannot be its own component"
            raise ValueError(msg)
        return value


class RecordFile(NewRecord):
    schema_version: int = Field(ge=1, le=SCHEMA_VERSION)
    next_number: dict[Kind, Annotated[int, Field(ge=1)]]

    @field_validator("next_number")
    @classmethod
    def every_kind_has_a_counter(cls, value: dict[Kind, int]) -> dict[Kind, int]:
        missing = [kind.value for kind in Kind if kind not in value]
        if missing:
            msg = f"no counter for {', '.join(missing)}"
            raise ValueError(msg)
        return value


def field_errors(error: ValidationError) -> str:
    lines = []
    for item in error.errors():
        where = ".".join(str(part) for part in item["loc"]) or "input"
        count = f" (it has {len(item['input'])})" if item["type"] in {"string_too_long", "string_too_short"} else ""
        lines.append(f"{where}: {item['msg']}{count}")
    return "; ".join(lines)


def repo_root() -> Path:
    here = Path.cwd()
    for folder in (here, *here.parents):
        if (folder / ".git").exists():
            return folder
    raise RefusalError(
        ErrorCode.ENVIRONMENT,
        "The current folder is not inside a git repository.",
        "Run the command from inside the repository whose records are meant.",
    )


def record_folder(root: Path, short_name: str) -> Path:
    return root / RECORDS_FOLDER / short_name


def existing_records(root: Path) -> list[str]:
    return sorted(path.parent.name for path in (root / RECORDS_FOLDER).glob(f"*/{RECORD_FILE}") if path.is_file())


@contextmanager
def file_errors_refused() -> Generator[None]:
    # A file or folder in a state Blueprint cannot work with is the user's to fix, not a bug to report.
    try:
        yield
    except OSError as error:
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            f"{error.strerror}: {error.filename}",
            "Tell the user: that file or folder has to be fixed by hand before Blueprint can use it.",
        ) from None


@contextmanager
def locked(folder: Path) -> Generator[None]:
    handle = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, RecursionError):  # not JSON, not text, or nested too deeply to read
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"{path} is not valid JSON.",
            f"Tell the user that {path} was changed outside Blueprint and has to be repaired by hand.",
        ) from None


def write_json(path: Path, data: object) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        # A process killed here leaves the old file or the new one, never half of one.
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def unit_ids(folder: Path) -> list[str]:
    ids = [path.stem for path in folder.glob("*.json") if UNIT_ID.fullmatch(path.stem) and path.is_file()]
    return sorted(ids, key=lambda unit: (unit[0], int(unit[1:])))


def check_counters(record: RecordFile, ids: list[str], where: Path) -> None:
    for kind in Kind:
        highest = max((int(unit[1:]) for unit in ids if unit[0] == kind), default=0)
        if highest >= record.next_number[kind]:
            raise RefusalError(
                ErrorCode.CONFLICT,
                f"{where} gives {record.next_number[kind]} as the next {kind.value} number, but unit "
                f"{kind.value}{highest:03} exists, so a number would be handed out twice.",
                f"Tell the user that {where} was changed outside Blueprint: "
                f"next_number.{kind.value} has to be {highest + 1}.",
            )


def check_version(raw: object, where: Path) -> None:
    version = raw.get("schema_version") if isinstance(raw, dict) else None
    if isinstance(version, int) and version > SCHEMA_VERSION:
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            f"{where} has schema version {version}; this Blueprint reads up to version {SCHEMA_VERSION}.",
            "Tell the user to update the Blueprint plugin.",
        )


def load(root: Path, short_name: str) -> RecordFile:
    folder = record_folder(root, short_name)
    path = where = folder / RECORD_FILE
    if not path.is_file():
        known = ", ".join(existing_records(root)) or "none yet"
        raise RefusalError(
            ErrorCode.NOT_FOUND,
            f"There is no record named {short_name!r} in {root / RECORDS_FOLDER}.",
            f"Records here: {known}. `blueprint record create` makes one.",
        )
    check_version(read_json(path), where)
    try:
        # Strict, from the text: true is not a counter and "3" is not a number, as the PR check will also hold.
        record = RecordFile.model_validate_json(path.read_bytes(), strict=True)
    except ValidationError as error:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"{where} is not a valid record file.",
            f"Tell the user that {where} was changed outside Blueprint. To fix in it: {field_errors(error)}",
        ) from None
    if record.short_name != short_name:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"{where} names the record {record.short_name!r}, but its folder is {short_name!r}.",
            f"Tell the user that short_name in {where} has to be {short_name!r}, the folder's name.",
        )
    check_counters(record, unit_ids(folder), where)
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
    with locked(root):
        if (folder / RECORD_FILE).is_file():
            raise RefusalError(
                ErrorCode.CONFLICT,
                f"A record named {new.short_name!r} already exists in {folder}.",
                f"`blueprint record show {new.short_name}` returns it. A new record needs another short_name.",
            )
        check_parent(root, new)
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / RECORD_FILE, record.model_dump(mode="json"))
    return record


def take_number(root: Path, short_name: str, kind: Kind) -> int:
    folder = record_folder(root, short_name)
    load(root, short_name)
    # Two processes reading the same counter would both hand out its number, so one waits for the other.
    with locked(folder):
        record = load(root, short_name)
        number = record.next_number[kind]
        counters = record.next_number | {kind: number + 1}
        # Saved before the number is returned, so a number that was handed out is never handed out again.
        write_json(folder / RECORD_FILE, record.model_dump(mode="json") | {"next_number": counters})
    return number
