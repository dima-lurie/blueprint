import sys

from blueprint import crash
from blueprint.commands import COMMANDS, next_actions
from blueprint.reply import ErrorCode, Failure, Ok, RefusalError, Reply, to_json


def dispatch(argv: list[str]) -> Ok:
    known = ", ".join(COMMANDS)
    if not argv:
        raise RefusalError(
            ErrorCode.UNKNOWN_COMMAND,
            "No command was given.",
            f"Run one of: {known}.",
        )
    for words in (1, 2):
        name = " ".join(argv[:words])
        # Split again, so one argument holding "record show" is not taken for the two words.
        if name in COMMANDS and name.split(" ") == argv[:words]:
            return Ok(COMMANDS[name].run(argv[words:]), next_actions())
    raise RefusalError(
        ErrorCode.UNKNOWN_COMMAND,
        f"There is no command named {' '.join(argv[:2])!r}.",
        f"Run one of: {known}.",
    )


def internal_error(exc: Exception, argv: list[str]) -> Failure:
    saved = crash.save(exc, argv)
    where = f"The details are saved in {saved}." if saved else "The details could not be saved to a file."
    return Failure(
        ErrorCode.INTERNAL,
        "Blueprint failed with an internal error; this is a bug in Blueprint, not in the input.",
        f"Tell the user that Blueprint hit a bug. {where} Do not retry the same command.",
        [],
    )


def main(argv: list[str]) -> int:
    try:
        reply: Reply = dispatch(argv)
    except KeyboardInterrupt:
        return 130  # no reply and no traceback; the launcher reports the missing reply
    except RefusalError as refusal:
        reply = Failure(refusal.code, refusal.message, refusal.hint, next_actions())
    except Exception as exc:  # the one guard that keeps any crash inside the reply envelope
        reply = internal_error(exc, argv)
    sys.stdout.write(to_json(reply) + "\n")
    return 0 if isinstance(reply, Ok) else 1
