import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from blueprint.reply import ErrorCode, NextAction, Refusal

PLUGIN_MANIFEST = Path(__file__).resolve().parents[2] / ".claude-plugin" / "plugin.json"


@dataclass(frozen=True)
class Command:
    about: str
    run: Callable[[list[str]], dict[str, object]]


def version() -> str:
    return json.loads(PLUGIN_MANIFEST.read_text())["version"]


def status(args: list[str]) -> dict[str, object]:
    if args:
        raise Refusal(
            ErrorCode.INVALID_INPUT,
            f"status takes no arguments, got: {' '.join(args)}",
            "Run `blueprint status` with nothing after it.",
        )
    return {"version": version()}


COMMANDS: dict[str, Command] = {
    "status": Command("Show what can be done now.", status),
}


def next_actions() -> list[NextAction]:
    return [
        NextAction(f"blueprint {name}", command.about)
        for name, command in COMMANDS.items()
    ]
