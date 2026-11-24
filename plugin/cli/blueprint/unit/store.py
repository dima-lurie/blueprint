from pathlib import Path

from pydantic import ValidationError

from blueprint.cli.reply import ErrorCode, RefusalError, field_errors
from blueprint.shared import repo
from blueprint.unit.model import UNIT_NUMBER, UNIT_NUMBER_SHAPE, UnitFile


def unit_file(folder: Path, number: str) -> Path:
    return folder / f"{number}.json"


def unit_numbers(folder: Path) -> list[str]:
    numbers = [path.stem for path in folder.glob("*.json") if UNIT_NUMBER.fullmatch(path.stem) and path.is_file()]
    return sorted(numbers, key=lambda unit: (unit[0], int(unit[1:])))


def check_numbers(numbers: list[str]) -> None:
    malformed = [number for number in numbers if not UNIT_NUMBER.fullmatch(number)]
    if malformed:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"Not a unit number: {', '.join(malformed)}.",
            f"A unit number is {UNIT_NUMBER_SHAPE}.",
        )


def read_unit(path: Path) -> UnitFile | str:
    try:
        # Strict, from the text, as for record.json: a file is held to the model exactly.
        unit = UnitFile.model_validate_json(path.read_bytes(), strict=True)
    except ValidationError as error:
        return field_errors(error)
    if unit.number != path.stem:
        return f"id: {unit.id} is not a revision of {path.stem}, the unit its file name says"
    return unit


def read_units(folder: Path, numbers: list[str]) -> dict[str, UnitFile]:
    read = {number: read_unit(unit_file(folder, number)) for number in numbers}
    # Every faulty file is named at once, so they can all be repaired before the next try.
    faults = [f"{number}.json: {found}." for number, found in read.items() if isinstance(found, str)]
    if faults:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"Unit files in {folder} do not fit the unit model. {' '.join(faults)}",
            "Tell the user that these files were changed outside Blueprint and have to be repaired by hand.",
        )
    return {number: unit for number, unit in read.items() if isinstance(unit, UnitFile)}


def write_unit(folder: Path, unit: UnitFile) -> None:
    repo.write_json(unit_file(folder, unit.number), unit.stored())
