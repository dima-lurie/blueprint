from pathlib import Path

from pydantic import ValidationError

from blueprint.cli.reply import field_errors
from blueprint.links.model import LINKED_KINDS, LINKS_FILE, LINKS_FOLDER, LINKS_SUFFIX, PLANNED, LinksFile
from blueprint.shared import repo
from blueprint.unit.model import Kind
from blueprint.unit.store import Faulty, as_far_as_read


def links_file(folder: Path, number: str) -> Path:
    return folder / LINKS_FOLDER / f"{number}{LINKS_SUFFIX}"


def relative(number: str) -> str:
    return f"{LINKS_FOLDER}/{number}{LINKS_SUFFIX}"


def is_linked(number: str) -> bool:
    return Kind(number[0]) in LINKED_KINDS


def links_numbers(folder: Path) -> list[str]:
    # The units the folder's links files are named after.
    found = folder / LINKS_FOLDER
    if not found.is_dir():
        return []
    return sorted(match[1] for path in found.iterdir() if (match := LINKS_FILE.fullmatch(path.name)) and path.is_file())


def read_links(path: Path) -> LinksFile | Faulty:
    data = path.read_bytes()
    try:
        # Strict, from the text, as for a unit: a file is held to the model exactly.
        return LinksFile.model_validate_json(data, strict=True)
    except ValidationError as error:
        return Faulty(field_errors(error), as_far_as_read(data))


def write_links(folder: Path, number: str, links: LinksFile) -> None:
    path = links_file(folder, number)
    path.parent.mkdir(exist_ok=True)
    repo.write_json(path, links.stored())


def write_planned(folder: Path, number: str) -> None:
    write_links(folder, number, PLANNED)
