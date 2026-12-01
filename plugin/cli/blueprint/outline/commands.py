from pydantic import ValidationError

from blueprint.cli.args import Usage, parse
from blueprint.cli.command import Command
from blueprint.cli.reply import ErrorCode, RefusalError, field_errors
from blueprint.cli.stdin import read_input
from blueprint.outline import store
from blueprint.outline.model import Outline
from blueprint.outline.places import problems, required_places
from blueprint.record import store as records
from blueprint.shared import repo

SCHEMA = Usage("blueprint outline schema")
REVISE = Usage(
    "blueprint outline revise <short_name>, with the whole outline as JSON on standard input",
    positional="short_name",
)


def schema(args: list[str]) -> dict[str, object]:
    parse(args, SCHEMA)
    return {
        "schema": Outline.model_json_schema(),
        "detail": "declared_sections holds only the record's own sections. The sections its types require come from "
        "`blueprint record schema --type <name>`. `blueprint outline revise` replaces the whole file, so send both "
        "lists, the one that did not change as well.",
    }


def written() -> Outline:
    try:
        return Outline.model_validate(read_input(SCHEMA.text))
    except ValidationError as error:
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"The outline was not revised. {field_errors(error)}",
            f"Fix every field named and send it again. `{SCHEMA.text}` returns the schema.",
        ) from None


def revise(args: list[str]) -> dict[str, object]:
    short_name = parse(args, REVISE).positional
    records.check_short_name(short_name)
    outline = written()
    root = repo.repo_root()
    folder = records.record_folder(root, short_name)
    with repo.file_errors_refused():
        records.load(root, short_name)
        # Under the lock that unit writes take, so no unit is placed where this outline is being changed.
        with repo.locked(folder):
            record = records.load(root, short_name)
            found = problems(record.types, outline)
            if found:
                raise RefusalError(
                    ErrorCode.INVALID_INPUT,
                    f"The outline was not revised. {'; '.join(found)}.",
                    f"The record's types ({', '.join(record.types)}) require: "
                    f"{required_places(record.types).listed()}. A section is declared under one of these topics; "
                    "a mark is put on one of these topics or sections.",
                )
            store.write_outline(folder, outline)
    return {"outline": outline.stored(), "folder": str(folder)}


COMMANDS = [
    Command("outline", "schema", "Return the schema of the JSON that `outline revise` takes.", schema),
    Command(
        "outline",
        "revise",
        "Replace a record's outline (its declared sections and its not-applicable marks) with JSON on standard input.",
        revise,
    ),
]
