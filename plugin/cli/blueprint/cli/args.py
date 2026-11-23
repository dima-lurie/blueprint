from dataclasses import dataclass

from blueprint.cli.reply import ErrorCode, RefusalError


@dataclass(frozen=True)
class Usage:
    text: str
    positional: str = ""
    lists: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Parsed:
    positional: str
    lists: dict[str, list[str]]


def refusal(usage: Usage, message: str) -> RefusalError:
    return RefusalError(ErrorCode.INVALID_INPUT, message, f"Run it as: {usage.text}")


def parse(args: list[str], usage: Usage) -> Parsed:
    positional: str | None = None
    lists: dict[str, list[str]] = {name: [] for name in usage.lists}
    rest = iter(args)
    for arg in rest:
        if arg.startswith("-"):
            name = arg.removeprefix("--")
            if not arg.startswith("--") or name not in lists:
                raise refusal(usage, f"{arg!r} is not a flag of this command.")
            value = next(rest, None)
            if value is None or value.startswith("-"):
                raise refusal(usage, f"{arg} needs a value after it.")
            lists[name].append(value)
        elif positional is not None or not usage.positional:
            raise refusal(usage, f"Unexpected argument {arg!r}.")
        else:
            positional = arg
    if usage.positional and positional is None:
        raise refusal(usage, f"<{usage.positional}> is missing.")
    return Parsed(positional or "", lists)
