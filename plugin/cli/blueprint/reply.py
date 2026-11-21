from dataclasses import asdict, dataclass
from enum import StrEnum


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


class Refusal(Exception):
    def __init__(self, code: ErrorCode, message: str, hint: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


type Reply = dict[str, object]


def ok(fields: dict[str, object], next_actions: list[NextAction]) -> Reply:
    return {"ok": True, **fields, "next": [asdict(a) for a in next_actions]}


def failure(
    code: ErrorCode, message: str, hint: str, next_actions: list[NextAction]
) -> Reply:
    return {
        "ok": False,
        "error": code,
        "message": message,
        "hint": hint,
        "next": [asdict(a) for a in next_actions],
    }
