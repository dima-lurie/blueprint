import os
import platform
import traceback
from datetime import UTC, datetime
from pathlib import Path


def crash_dir() -> Path:
    state = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    return Path(state) / "blueprint" / "crashes"


def save(exc: Exception, argv: list[str]) -> Path | None:
    now = datetime.now(UTC)
    report = "\n".join(
        [
            f"time: {now.isoformat(timespec='seconds')}",
            f"arguments: {argv}",
            f"python: {platform.python_version()} on {platform.platform()}",
            "",
            "".join(traceback.format_exception(exc)),
        ]
    )
    try:
        path = crash_dir() / f"{now:%Y%m%dT%H%M%S}-{os.getpid()}.txt"
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # The arguments may hold the user's text, so only the user can read the report.
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w"
        ) as f:
            f.write(report)
    except (OSError, RuntimeError):  # RuntimeError: no home folder can be worked out
        return None
    return path
