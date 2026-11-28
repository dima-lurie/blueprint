import json
from dataclasses import asdict, dataclass
from enum import StrEnum

from pydantic import ValidationError


class ErrorCode(StrEnum):
    INVALID_INPUT = "invalid_input"
    UNKNOWN_COMMAND = "unknown_command"
    NOT_ALLOWED_NOW = "not_allowed_now"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    ENVIRONMENT = "environment"
    INTERNAL = "internal"


@dataclass(frozen=True)
class NextAction:
    command: str
    about: str


class RefusalError(Exception):
    def __init__(self, code: ErrorCode, message: str, hint: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


ENVELOPE_KEYS = frozenset({"ok", "error", "message", "hint", "next"})


@dataclass(frozen=True)
class Ok:
    fields: dict[str, object]
    next: list[NextAction]

    def __post_init__(self) -> None:
        clash = sorted(ENVELOPE_KEYS & self.fields.keys())
        if clash:
            msg = f"a command's fields use envelope names: {clash}"
            raise ValueError(msg)


@dataclass(frozen=True)
class Failure:
    error: ErrorCode
    message: str
    hint: str
    next: list[NextAction]


type Reply = Ok | Failure


def to_json(reply: Reply) -> str:
    next_actions = [asdict(action) for action in reply.next]
    match reply:
        case Ok():
            body = {"ok": True, **reply.fields, "next": next_actions}
        case Failure():
            body = {
                "ok": False,
                "error": reply.error,
                "message": reply.message,
                "hint": reply.hint,
                "next": next_actions,
            }
    # Python writes NaN and Infinity, which are not JSON; refused here, they never reach a reply.
    return json.dumps(body, allow_nan=False)


def field_errors(error: ValidationError) -> str:
    lines = []
    for item in error.errors():
        where = ".".join(str(part) for part in item["loc"]) or "input"
        count = f" (it has {len(item['input'])})" if item["type"] in {"string_too_long", "string_too_short"} else ""
        lines.append(f"{where}: {item['msg']}{count}")
    return "; ".join(lines)
