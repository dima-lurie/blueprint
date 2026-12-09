# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""The repo's dev CLI (agent-contracts/env.md E2): `dev <noun> <verb>`, each noun sent to the script behind it.

    dev                         lists the commands
    dev issue <verb> ...        scripts/issue.py (E4, E5)
    dev release prepare|publish scripts/release.py (E8)
    dev env setup               puts dev on the PATH and points git at .githooks/

Run through the launcher `dev` at the repo root: `./dev env setup` once, then `dev` from anywhere in a checkout.

Prints one JSON object: {"ok": true, ...} or {"ok": false, "error", "message", "hint"?, ...}.
"""

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import issue
import release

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
    "release": ["prepare [--level patch|minor|major]", "publish <commit> --before <sha>"],
    "env": ["setup"],
}
LINK = Path(".local", "bin", "dev")  # under the home folder
HOOKS = ".githooks"


def listing() -> list[str]:
    return [f"dev {noun} {verb}" for noun, verbs in COMMANDS.items() for verb in verbs]


def usage(message: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": "usage",
        "message": message,
        "hint": "run dev with no arguments to list the commands",
        "commands": listing(),
    }


def setup(cwd: Path) -> dict[str, Any]:
    repo = issue.Repo.at(cwd)
    target = repo.main_dir / "dev"
    link = Path.home() / LINK
    if link.is_symlink() and link.resolve() == target.resolve():
        linked = False
    elif link.exists() or link.is_symlink():
        return {
            "ok": False,
            "error": "path_exists",
            "message": f"{link} exists and is not a link to {target}",
            "hint": "look at what it is; if it may go, remove it and run dev env setup again",
        }
    else:
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)
        linked = True
    # Shared by every worktree of the clone; the path is relative to each worktree's root.
    repo.git("config", "core.hooksPath", HOOKS)
    reply: dict[str, Any] = {"ok": True, "link": str(link), "linked": linked, "target": str(target), "hooks": HOOKS}
    on_path = str(link.parent) in os.environ.get("PATH", "").split(os.pathsep)
    reply["on_path"] = on_path
    if not on_path:
        reply["hint"] = f"add {link.parent} to PATH in your shell's profile, then open a new shell"
    return reply


def env(verb: str, rest: list[str], cwd: Path) -> dict[str, Any]:
    if rest:
        return usage(f"dev env {verb} takes no arguments")
    try:
        return setup(cwd)
    except issue.RefusalError as e:
        return {"ok": False, "error": e.code, "message": e.message, **({"hint": e.hint} if e.hint else {})}
    except issue.CommandFailedError as e:
        return {"ok": False, "error": "command_failed", "message": str(e)}
    except Exception as e:  # the caller gets an envelope, never a traceback
        return {"ok": False, "error": "internal", "message": f"{type(e).__name__}: {e}"}


def release_argv(verb: str, rest: list[str]) -> list[str] | None:
    if verb == "publish":
        return ["publish", *rest]
    return rest if rest[:1] in ([], ["--level"]) else None  # prepare: release.py with no mode


ROUTES: dict[str, Callable[[str, list[str], Path], dict[str, Any]]] = {
    "issue": lambda verb, rest, cwd: issue.execute([verb, *rest], cwd),
    "release": lambda verb, rest, cwd: (
        release.execute(argv, cwd) if (argv := release_argv(verb, rest)) is not None else usage("unknown arguments")
    ),
    "env": env,
}


def execute(argv: list[str], cwd: Path) -> dict[str, Any]:
    match argv:
        case []:
            return {"ok": True, "commands": listing()}
        case [noun, verb, *rest] if verb in {v.split()[0] for v in COMMANDS.get(noun, [])}:
            return ROUTES[noun](verb, rest, cwd)
        case [noun, *_] if noun in COMMANDS:
            return usage(f"dev {noun} has no such verb")
        case _:
            return usage(f"no such command: dev {' '.join(argv)}")


def main() -> int:
    result = execute(sys.argv[1:], Path.cwd())
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
