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
    path = crash_dir() / f"{now:%Y%m%dT%H%M%S}-{os.getpid()}.txt"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report)
    except OSError:
        return None
    return path
