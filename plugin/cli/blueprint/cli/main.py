import sys
from dataclasses import replace

from blueprint.cli import crash
from blueprint.cli.index import COMMANDS, next_actions
from blueprint.cli.reply import ErrorCode, Failure, Ok, Partial, RefusalError, Reply, to_json


def dispatch(argv: list[str]) -> Ok | Partial:
    # A command is its first two words, matched exactly; the arguments after them go to the command's parser.
    command = COMMANDS.get((argv[0], argv[1])) if len(argv) >= 2 else None
    if command is None:
        given = " ".join(argv[:2])
        raise RefusalError(
            ErrorCode.UNKNOWN_COMMAND,
            f"There is no command named {given!r}." if argv else "No command was given.",
            f"Run one of: {', '.join(command.spelling for command in COMMANDS.values())}.",
        )
    answer = command.run(argv[2:])
    if isinstance(answer, Partial):
        return replace(answer, next=next_actions())
    return Ok(answer, next_actions())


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
        # Inside the guard: fields that cannot be written as a JSON reply are a crash like any other.
        text = to_json(reply)
    except KeyboardInterrupt:
        return 130  # no reply and no traceback; the launcher reports the missing reply
    except RefusalError as refusal:
        reply = Failure(refusal.code, refusal.message, refusal.hint, next_actions())
        text = to_json(reply)
    except Exception as exc:  # the one guard that keeps any crash inside the reply envelope
        reply = internal_error(exc, argv)
        text = to_json(reply)
    sys.stdout.write(text + "\n")
    # A partial reply is one the caller can use, so it does not stop a chain of commands.
    return 1 if isinstance(reply, Failure) else 0


def run() -> None:
    # The entry point of the package a pinned release is installed as (pyproject.toml); run.py does the same.
    sys.exit(main(sys.argv[1:]))
