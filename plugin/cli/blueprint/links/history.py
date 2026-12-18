import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from blueprint.cli.reply import ErrorCode, RefusalError

# Renames are found with no practical limit, so that no setting of the user's changes which file a place is looked for
# in (links:D036).
RENAMES = ["-M", "-l32767"]


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        env=os.environ | {"LC_ALL": "C"},
        check=False,
    )
    if result.returncode != 0:
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            f"git {args[0]} failed: {result.stderr.decode(errors='replace').strip()}",
            "Run the command in a git repository, where git works.",
        )
    return result.stdout


def check_full_history(root: Path) -> None:
    # A shallow clone has lost the commits a baseline may be, and would answer otherwise than a full one.
    if git(root, "rev-parse", "--is-shallow-repository").strip() == b"true":
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            "This clone is shallow, so the commits the links files were last written in may be missing from it.",
            "Fetch the whole history, with `git fetch --unshallow`, or in CI with a checkout of fetch-depth 0, then "
            "run the check again.",
        )


def last_written(root: Path, path: str) -> str:
    # The commit that last wrote a committed file, as git names it for that file alone (links:D008, D038).
    return git(root, "rev-list", "-1", "HEAD", "--", path).decode().strip()


def changes(root: Path, base: str) -> dict[str, str | None]:
    # The files changed since base in the working tree, by their path at base: each one's path now, or None when it
    # was deleted.
    fields = git(root, "diff", *RENAMES, "--name-status", "-z", base, "--").decode(errors="surrogateescape").split("\0")
    found: dict[str, str | None] = {}
    index = 0
    while index < len(fields) and fields[index]:
        status = fields[index]
        if status[0] == "R":
            found[fields[index + 1]] = fields[index + 2]
            index += 3
        else:
            found[fields[index + 1]] = None if status[0] == "D" else fields[index + 1]
            index += 2
    return found


@dataclass
class Cache:
    # What git has answered, kept for the rest of a check: many units share a baseline.
    root: Path
    changed: dict[str, dict[str, str | None]] = field(default_factory=dict)

    def changes(self, base: str) -> dict[str, str | None]:
        if base not in self.changed:
            self.changed[base] = changes(self.root, base)
        return self.changed[base]


def dirty(root: Path) -> set[str]:
    # Every file the working tree or the index has otherwise than HEAD: changed, staged, deleted or untracked, a
    # renamed one under both its names.
    found: set[str] = set()
    fields = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all").decode(errors="surrogateescape")
    entries = fields.split("\0")
    index = 0
    while index < len(entries) and entries[index]:
        found.add(entries[index][3:])
        if entries[index][0] in "RC":
            index += 1
            found.add(entries[index])
        index += 1
    return found
