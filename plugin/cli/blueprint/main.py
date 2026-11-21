import json
import sys

from blueprint import crash
from blueprint.commands import COMMANDS, next_actions
from blueprint.reply import ErrorCode, Refusal, Reply, failure, ok


def dispatch(argv: list[str]) -> Reply:
    known = ", ".join(COMMANDS)
    if not argv:
        raise Refusal(
            ErrorCode.UNKNOWN_COMMAND,
            "No command was given.",
            f"Run one of: {known}.",
        )
    name, *args = argv
    if name not in COMMANDS:
        raise Refusal(
            ErrorCode.UNKNOWN_COMMAND,
            f"There is no command named {name!r}.",
            f"Run one of: {known}.",
        )
    return ok(COMMANDS[name].run(args), next_actions())


def internal_error(exc: Exception, argv: list[str]) -> Reply:
    saved = crash.save(exc, argv)
    where = (
        f"The details are saved in {saved}."
        if saved
        else "The details could not be saved to a file."
    )
    return failure(
        ErrorCode.INTERNAL,
        "Blueprint failed with an internal error; this is a bug in Blueprint, not in the input.",
        f"Tell the user that Blueprint hit a bug. {where} Do not retry the same command.",
        [],
    )


def main(argv: list[str]) -> int:
    try:
        reply = dispatch(argv)
    except Refusal as refusal:
        reply = failure(refusal.code, refusal.message, refusal.hint, next_actions())
    # The one guard that keeps any crash inside the reply envelope
    except Exception as exc:  # noqa: BLE001
        reply = internal_error(exc, argv)
    sys.stdout.write(json.dumps(reply) + "\n")
    return 0 if reply["ok"] else 1
