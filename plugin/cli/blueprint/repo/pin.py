import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

PIN_FILE = ".blueprint.toml"
VERSION = r"^[0-9]+\.[0-9]+\.[0-9]+$"


class Release(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(pattern=VERSION)


class PinFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    blueprint: Release


def text(version: str) -> str:
    return (
        "# The Blueprint release this repository uses: the blueprint command runs it, whatever release of the\n"
        "# plugin is installed. blueprint repo setup wrote it; a move to another release changes this line.\n"
        "[blueprint]\n"
        f'version = "{version}"\n'
    )


def read(path: Path) -> str | None:
    """The pinned version, or None when the file cannot be used as written."""
    try:
        return PinFile.model_validate(tomllib.loads(path.read_text(encoding="utf-8"))).blueprint.version
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, ValidationError):
        return None
