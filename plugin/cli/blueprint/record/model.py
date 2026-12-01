import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from blueprint.shared.described import DescribedEnum
from blueprint.topics.model import TypeName
from blueprint.unit.model import TRIMMED, Kind

SCHEMA_VERSION = 1
# One pattern for every place a short name is taken, and it bounds the length: the name becomes a folder.
SHORT_NAME_PATTERN = r"^[a-z][a-z0-9-]{0,39}$"
SHORT_NAME = re.compile(SHORT_NAME_PATTERN)
SHORT_NAME_SHAPE = "at most 40 lowercase letters, digits and hyphens, starting with a letter"
SYSTEM = TypeName.SYSTEM

ShortName = Annotated[str, Field(pattern=SHORT_NAME_PATTERN)]


class Status(DescribedEnum):
    PLANNED = "planned", "No code yet; the record may be incomplete, and the check step skips it."
    BUILT = "built", "The record has code, and the check step holds the code to it."


class NewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, TRIMMED] = Field(max_length=80, description="The record's title, as a person would say it.")
    short_name: ShortName = Field(
        description=f"{SHORT_NAME_SHAPE.capitalize()}. Names the record's folder and prefixes "
        f"a reference to one of its units from outside the record, as in auth:{Kind.DECISION}003.",
    )
    types: list[TypeName] = Field(
        min_length=1,
        description="The record's types. Its required topics are those of all its types together.",
    )
    status: Status = Field(default=Status.PLANNED, description=Status.described())
    parent: ShortName | None = Field(
        default=None,
        description=f"The short name of the {SYSTEM} record this record is a component of.",
    )
    components: list[ShortName] = Field(
        default=[],
        description=f"Only for a record with the type {SYSTEM}: the short names of its components. "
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
    def no_repeats[T: str](cls, value: list[T]) -> list[T]:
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
