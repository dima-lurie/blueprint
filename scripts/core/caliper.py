# /// script
# requires-python = ">=3.12"
# dependencies = ["tomlkit>=0.15,<0.16"]
# ///
"""The repo's own CLI, caliper (agent-contracts/core.md E2): `caliper <noun> <verb>`, each noun sent to its script.

    caliper                          lists the commands
    caliper issue <verb> ...         scripts/issues/issue.py (E4, E5)
    caliper project sync             scripts/issues/project.py (E3)
    caliper release prepare|publish  scripts/releases/release.py (E8)

Run through the launcher `caliper` at the repo root; `make setup` puts it on the PATH, and until then `./caliper`
from the repo root does the same.

Prints one JSON object: {"ok": true, ...} or {"ok": false, "error", "message", "hint"?, ...}.
"""

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

# Run as a file, a script has only its own folder on the path: the folder above it holds the pieces it imports.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from issues import issue
from issues import project
from releases import release

COMMANDS = {
    "issue": [
        "start <n> <slug>",
        "status <n>",
        "claim <n> [--force]",
        "next",
        "list",
        "ready <n>",
        "draft <n>",
        "finish <n> [--not-planned]",
    ],
    "project": ["sync [--dry-run]"],
    "release": ["prepare [--level patch|minor|major]", "publish <commit> --before <sha>"],
}


def listing() -> list[str]:
    return [f"caliper {noun} {verb}" for noun, verbs in COMMANDS.items() for verb in verbs]


def usage(message: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": "usage",
        "message": message,
        "hint": "run caliper with no arguments to list the commands",
        "commands": listing(),
    }


def release_argv(verb: str, rest: list[str]) -> list[str] | None:
    if verb == "publish":
        return ["publish", *rest]
    return rest if rest[:1] in ([], ["--level"]) else None  # prepare: release.py with no mode


ROUTES: dict[str, Callable[[str, list[str], Path], dict[str, Any]]] = {
    "issue": lambda verb, rest, cwd: issue.execute([verb, *rest], cwd),
    "project": lambda verb, rest, cwd: project.execute([verb, *rest], cwd),
    "release": lambda verb, rest, cwd: (
        release.execute(argv, cwd) if (argv := release_argv(verb, rest)) is not None else usage("unknown arguments")
    ),
}


def execute(argv: list[str], cwd: Path) -> dict[str, Any]:
    match argv:
        case []:
            return {"ok": True, "commands": listing()}
        case [noun, verb, *rest] if verb in {v.split()[0] for v in COMMANDS.get(noun, [])}:
            return ROUTES[noun](verb, rest, cwd)
        case [noun, *_] if noun in COMMANDS:
            return usage(f"caliper {noun} has no such verb")
        case _:
            return usage(f"no such command: caliper {' '.join(argv)}")


def main() -> int:
    result = execute(sys.argv[1:], Path.cwd())
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
