import fcntl
import json
import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from blueprint.cli.reply import ErrorCode, RefusalError


def repo_root() -> Path:
    try:
        here = Path.cwd()
    except FileNotFoundError:
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            "The current folder no longer exists.",
            "Run the command from inside the repository whose records are meant.",
        ) from None
    for folder in (here, *here.parents):
        if (folder / ".git").exists():
            return folder
    raise RefusalError(
        ErrorCode.ENVIRONMENT,
        "The current folder is not inside a git repository.",
        "Run the command from inside the repository whose records are meant.",
    )


@contextmanager
def file_errors_refused() -> Generator[None]:
    # A file or folder in a state Blueprint cannot work with is the user's to fix, not a bug to report.
    try:
        yield
    except OSError as error:
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            f"{error.strerror}: {error.filename}",
            "Tell the user: that file or folder has to be fixed by hand before Blueprint can use it.",
        ) from None


@contextmanager
def locked(folder: Path) -> Generator[None]:
    handle = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, RecursionError):  # not JSON, not text, or nested too deeply to read
        raise RefusalError(
            ErrorCode.INVALID_INPUT,
            f"{path} is not valid JSON.",
            f"Tell the user that {path} was changed outside Blueprint and has to be repaired by hand.",
        ) from None


def write_json(path: Path, data: object) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        # A process killed here leaves the old file or the new one, never half of one.
        temporary.replace(path)
    except OSError as error:
        # The temporary file is gone by the time the reply is read: name the file that was being written.
        raise OSError(error.errno, error.strerror, str(path)) from None
    finally:
        temporary.unlink(missing_ok=True)
