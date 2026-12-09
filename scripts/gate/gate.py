# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""The repo's own settings for the Python gate (agent-contracts/gate.md C4): the table `[gate]` in .caliper.toml.

    uv run scripts/gate/gate.py unset

`unset` names the environment variables of the repo's own that .githooks/pytest clears before the tests, beside
the ones every repo's gate clears (git's GIT_*, PYTEST_ADDOPTS, COVERAGE_*), which .githooks/isolate.sh holds.

    [gate]
    unset = ["BLUEPRINT_LIVE"]   # a variable that turns on a test run by hand only

Prints one JSON object: {"ok": true, "unset": [<name>, ...]} or {"ok": false, "error", "message", "hint"}.
"""

import json
import re
import sys
from enum import StrEnum
from pathlib import Path
from typing import Any

# Run as a file, a script has only its own folder on the path: the folder above it holds the pieces it imports.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings

TABLE = "gate"
# A name the shell can unset, and that .githooks/pytest can read out of this script's JSON as it is.
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
USAGE = "Run `uv run scripts/gate/gate.py unset`."


class ErrorCode(StrEnum):
    USAGE = "usage"
    INTERNAL = "internal"


def parse_gate(values: dict[str, Any]) -> list[str]:
    settings.check_keys(TABLE, values, {"unset"})
    names = values["unset"]
    if not isinstance(names, list) or not all(isinstance(n, str) and NAME.fullmatch(n) for n in names):
        raise settings.SettingsError(
            message=f"{TABLE}.unset in {settings.FILE} must be a list of environment variable names: letters, "
            "digits and `_`, not starting with a digit.",
            hint=f'Write the variables to clear, for example unset = ["MY_LIVE"], or unset = []. '
            f"{settings.EXAMPLE} shows an example.",
            field=f"{TABLE}.unset",
        )
    return names


def execute(argv: list[str], cwd: Path | None = None) -> dict[str, Any]:
    try:
        if argv != ["unset"]:
            return {"ok": False, "error": ErrorCode.USAGE, "message": f"Unknown arguments: {argv}.", "hint": USAGE}
        return {"ok": True, "unset": parse_gate(settings.load(cwd or Path.cwd()).table(TABLE))}
    except settings.SettingsError as e:
        return e.envelope()
    except Exception as e:  # the caller gets an envelope, never a traceback
        return {
            "ok": False,
            "error": ErrorCode.INTERNAL,
            "message": f"{type(e).__name__}: {e}",
            "hint": "This is a bug in scripts/gate/gate.py.",
        }


def main() -> int:
    result = execute(sys.argv[1:])
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
