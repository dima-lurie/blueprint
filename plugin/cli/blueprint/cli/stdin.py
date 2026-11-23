import json
import sys

from blueprint.cli.reply import ErrorCode, RefusalError


def read_input(schema_command: str) -> object:
    # A terminal would wait for typing that never comes; a closed standard input is None.
    text = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
    if not text.strip():
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            "Nothing was sent on standard input.",
            f"Send the JSON on standard input. `{schema_command}` returns its schema.",
        )
    try:
        return json.loads(text)
    except (ValueError, RecursionError):  # RecursionError: nested too deeply to read
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            "Standard input is not valid JSON.",
            f"Send one JSON object. `{schema_command}` returns its schema.",
        ) from None
