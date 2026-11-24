# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check that a commit message is a Conventional Commit (agent-contracts/env.md E7).

    uv run scripts/commits.py message <file>

Prints one JSON object: {"ok": true, ...} or {"ok": false, "error", "message", "hint"}.
"""

import json
import re
import sys
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any


class Type(StrEnum):
    FEAT = "feat"
    FIX = "fix"
    REFACTOR = "refactor"
    DOCS = "docs"
    TEST = "test"
    CI = "ci"
    CHORE = "chore"


class ErrorCode(StrEnum):
    USAGE = "usage"
    NO_FILE = "no_file"
    NO_MESSAGE = "no_message"
    NOT_CONVENTIONAL = "not_conventional"
    UNKNOWN_TYPE = "unknown_type"
    BAD_SCOPE = "bad_scope"
    INTERNAL = "internal"


TYPES = ", ".join(Type)
FORM = "<type>(<scope>)!: <subject>"
EXAMPLE = "for example `fix(cli): refuse an empty name`"
# The parts are matched loosely, so a wrong type or scope gets its own refusal.
SUBJECT = re.compile(r"(?P<type>[^\s():!]+)(\((?P<scope>[^()]*)\))?(?P<breaking>!)?: (?P<subject>\S.*)")
SCOPE = re.compile(r"[a-z0-9._/-]+")
# The openings git gives a merge commit's message; any other subject is judged, `Merge the parsers` too.
MERGE = re.compile(r"Merge (branch|branches|tag|tags|commit|commits|remote-tracking branch|remote-tracking branches) ")


class RefusalError(Exception):
    def __init__(self, code: ErrorCode, message: str, hint: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


@dataclass(frozen=True)
class Subject:
    merge: bool
    type: Type | None = None
    scope: str | None = None
    breaking: bool = False
    subject: str | None = None


def first_line(message: str) -> str:
    """The subject: the first line with text. git keeps a `#` line unless the editor ran, so it is not skipped."""
    lines = [line.rstrip() for line in message.splitlines() if line.strip()]
    if all(line.startswith("#") for line in lines):  # nothing, or only what git may strip as comments
        raise RefusalError(
            ErrorCode.NO_MESSAGE,
            "The commit message has no subject: it is empty, or every line starts with `#`.",
            f"Write a subject as {FORM}, {EXAMPLE}.",
        )
    return lines[0]


def parse(line: str) -> Subject:
    if MERGE.match(line):
        return Subject(merge=True)
    found = SUBJECT.fullmatch(line)
    if found is None:
        raise RefusalError(
            ErrorCode.NOT_CONVENTIONAL,
            f"`{line}` is not a Conventional Commit.",
            f"Write it as {FORM}, {EXAMPLE}. The type is one of: {TYPES}. The scope and the `!` are optional.",
        )
    if found["type"] not in Type:
        raise RefusalError(
            ErrorCode.UNKNOWN_TYPE,
            f"`{found['type']}` is not a commit type.",
            f"Use one of: {TYPES}. `feat` and `fix` are for a change to the plugin; repo tooling is `chore`.",
        )
    scope = found["scope"]
    if scope is not None and not SCOPE.fullmatch(scope):
        raise RefusalError(
            ErrorCode.BAD_SCOPE,
            f"`{scope}` is not a scope.",
            "A scope is lowercase letters, digits and `.`, `_`, `/` or `-`, for example `(cli)`; or leave it out.",
        )
    return Subject(False, Type(found["type"]), scope, found["breaking"] is not None, found["subject"])


def check_message(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise RefusalError(ErrorCode.NO_FILE, f"{path} is not a file.", "Pass the file that holds the commit message.")
    return asdict(parse(first_line(path.read_text(encoding="utf-8", errors="replace"))))


def dispatch(argv: list[str]) -> dict[str, Any]:
    match argv:
        case ["message", path]:
            return check_message(Path(path))
        case _:
            raise RefusalError(ErrorCode.USAGE, "Unknown arguments.", "Run `uv run scripts/commits.py message <file>`.")


def execute(argv: list[str]) -> dict[str, Any]:
    try:
        return {"ok": True, **dispatch(argv)}
    except RefusalError as e:
        return {"ok": False, "error": e.code, "message": e.message, "hint": e.hint}
    except Exception as e:  # the caller gets an envelope, never a traceback
        return {
            "ok": False,
            "error": ErrorCode.INTERNAL,
            "message": f"{type(e).__name__}: {e}",
            "hint": "This is a bug in scripts/commits.py.",
        }


def main() -> int:
    result = execute(sys.argv[1:])
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
