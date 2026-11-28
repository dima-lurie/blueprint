import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from blueprint.cli.reply import ErrorCode, RefusalError, field_errors
from blueprint.shared import repo
from blueprint.unit.model import ID_PATTERN, UNIT_NUMBER, UNIT_NUMBER_SHAPE, UnitFile, kind_order


@dataclass(frozen=True)
class Faulty:
    problems: str
    content: object


@dataclass(frozen=True)
class Units:
    sound: dict[str, UnitFile]
    faulty: dict[str, Faulty]

    @property
    def numbers(self) -> list[str]:
        return [*self.sound, *self.faulty]

    def titles(self) -> dict[str, str]:
        # A faulty file still holds its title when it is too long or another field is at fault.
        found = {number: unit.title for number, unit in self.sound.items()}
        for number, unit in self.faulty.items():
            title = unit.content.get("title") if isinstance(unit.content, dict) else None
            if isinstance(title, str):
                found[number] = title
        return found

    def places(self) -> dict[str, tuple[str, str | None]]:
        # Where each unit says it sits, a faulty one too when its file still names a topic.
        found: dict[str, tuple[str, str | None]] = {
            number: (unit.topic.value, unit.section) for number, unit in self.sound.items() if unit.topic is not None
        }
        for number, unit in self.faulty.items():
            content = unit.content if isinstance(unit.content, dict) else {}
            topic, section = content.get("topic"), content.get("section")
            if isinstance(topic, str):
                found[number] = (topic, section if isinstance(section, str) else None)
        return found

    def id_of(self, number: str) -> str | None:
        if number in self.sound:
            return self.sound[number].id
        content = self.faulty[number].content
        found = content.get("id") if isinstance(content, dict) else None
        if isinstance(found, str) and re.fullmatch(ID_PATTERN, found) and found.startswith(f"{number}."):
            return found
        return None

    def fix(self, short_name: str, number: str) -> str:
        if self.id_of(number) is None:
            return f"Tell the user that {number}.json has to be repaired by hand: its id cannot be read."
        return (
            f"`blueprint record show {short_name} --unit {number}` returns what its file holds. Send all its "
            f"fields, corrected, to `blueprint unit revise {short_name} --unit {number}`."
        )

    def faulty_fields(self, short_name: str, with_content: bool = False) -> dict[str, object]:
        # What a faulty file holds can be large, so it is returned only for a unit asked for by name.
        if not self.faulty:
            return {}
        return {
            "faulty": {
                number: {"problems": unit.problems, "fix": self.fix(short_name, number)}
                | ({"content": unit.content} if with_content else {})
                for number, unit in self.faulty.items()
            }
        }


def unit_file(folder: Path, number: str) -> Path:
    return folder / f"{number}.json"


def unit_numbers(folder: Path) -> list[str]:
    numbers = [path.stem for path in folder.glob("*.json") if UNIT_NUMBER.fullmatch(path.stem) and path.is_file()]
    return sorted(numbers, key=kind_order)


def check_numbers(numbers: list[str]) -> None:
    malformed = [number for number in numbers if not UNIT_NUMBER.fullmatch(number)]
    if malformed:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"Not a unit number: {', '.join(malformed)}.",
            f"A unit number is {UNIT_NUMBER_SHAPE}.",
        )


def not_json(constant: str) -> object:
    raise ValueError(constant)


def finite(number: str) -> float:
    value = float(number)
    if not math.isfinite(value):
        raise ValueError(number)
    return value


def as_far_as_read(data: bytes) -> object:
    # What a faulty file holds, so the agent can correct it: its JSON, or its text when a reply cannot hold it.
    try:
        # NaN and Infinity are not JSON, and a number as large as 1e999 reads as infinity;
        # passed on, either would turn the reply into an internal error.
        return json.loads(data, parse_constant=not_json, parse_float=finite)
    except (ValueError, RecursionError):
        return data.decode(errors="replace")


def read_unit(path: Path) -> UnitFile | Faulty:
    data = path.read_bytes()
    try:
        # Strict, from the text, as for record.json: a file is held to the model exactly.
        unit = UnitFile.model_validate_json(data, strict=True)
    except ValidationError as error:
        return Faulty(field_errors(error), as_far_as_read(data))
    if unit.number != path.stem:
        return Faulty(f"id: {unit.id} is not a revision of {path.stem}, the unit its file name says", unit.stored())
    return unit


def read_units(folder: Path, numbers: list[str]) -> Units:
    read = {number: read_unit(unit_file(folder, number)) for number in numbers}
    return Units(
        {number: unit for number, unit in read.items() if isinstance(unit, UnitFile)},
        {number: unit for number, unit in read.items() if isinstance(unit, Faulty)},
    )


def write_unit(folder: Path, unit: UnitFile) -> None:
    repo.write_json(unit_file(folder, unit.number), unit.stored())
