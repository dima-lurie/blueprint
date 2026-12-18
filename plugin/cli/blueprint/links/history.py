import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from blueprint.cli.reply import ErrorCode, RefusalError

# Paths are taken as written: a [ or a * in a file's name is that character.
GIT = ["git", "--literal-pathspecs"]
# The variables that would turn the literal paths into patterns, refuse --literal-pathspecs, or change -U0.
UNSET = ("GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS", "GIT_LITERAL_PATHSPECS", "GIT_DIFF_OPTS")
# The diff's settings fixed, so that no setting of the user's changes the hunks a range moves through (links:D036):
# renames found with no practical limit, no external diff, text conversion or colour, every file read as text, line
# endings ignored as the fingerprint ignores them, and one way of placing a hunk among equal lines.
RENAMES = ["--no-ext-diff", "--no-textconv", "-M", "-l32767"]
HUNKS = [
    *RENAMES,
    "--no-color",
    "--text",
    "--ignore-cr-at-eol",
    "--diff-algorithm=myers",
    "--indent-heuristic",
    "--inter-hunk-context=0",
    "-U0",
]
HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class Hunk:
    # Lines old_start to old_start + old_count - 1 of the old file became those of the new; a count of 0 is a block
    # added or removed after the line it starts at.
    old_start: int
    old_count: int
    new_start: int
    new_count: int


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(
        [*GIT, *args],
        cwd=root,
        capture_output=True,
        env={key: value for key, value in os.environ.items() if key not in UNSET} | {"LC_ALL": "C"},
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


def hunks(root: Path, base: str, old: str, new: str) -> list[Hunk]:
    # The hunks of one file's diff, from base to the working tree.
    found = []
    for line in git(root, "diff", *HUNKS, base, "--", old, *([new] if new != old else [])).splitlines():
        match = HUNK.match(line)
        if match:
            old_start, old_count, new_start, new_count = match.groups()
            found.append(
                Hunk(
                    int(old_start),
                    1 if old_count is None else int(old_count),
                    int(new_start),
                    1 if new_count is None else int(new_count),
                )
            )
    return found


def moved_line(line: int, found: list[Hunk], *, last: bool) -> int:
    # Where a line of the old file is in the new one. A line inside a replaced block goes to the block's first new
    # line, or for the last line of a range to its last, so the range takes in all of the block.
    offset = 0
    for hunk in found:
        if hunk.old_count == 0:
            # A block added after line old_start: it is above the first line of a range when it comes before it,
            # and inside the range when it comes before its last line.
            if hunk.old_start < line:
                offset += hunk.new_count
            continue
        end = hunk.old_start + hunk.old_count - 1
        if end < line:
            offset += hunk.new_count - hunk.old_count
        elif hunk.old_start <= line:
            first = hunk.old_start + offset
            return first + hunk.new_count - 1 if last else first
        else:
            break
    return line + offset


def follow(start: int, end: int, found: list[Hunk]) -> tuple[int, int] | None:
    # Moves lines start to end through git's hunks (links:D006): a hunk above shifts them, one below is ignored, and
    # one inside changes them. None when none of them is left, as when the code was moved elsewhere.
    new_start, new_end = moved_line(start, found, last=False), moved_line(end, found, last=True)
    return (new_start, new_end) if new_end >= new_start else None


@dataclass
class Cache:
    # What git has answered, kept for the rest of a check: many units share a baseline and a file.
    root: Path
    changed: dict[str, dict[str, str | None]] = field(default_factory=dict)
    diffs: dict[tuple[str, str, str], list[Hunk]] = field(default_factory=dict)

    def changes(self, base: str) -> dict[str, str | None]:
        if base not in self.changed:
            self.changed[base] = changes(self.root, base)
        return self.changed[base]

    def hunks(self, base: str, old: str, new: str) -> list[Hunk]:
        key = (base, old, new)
        if key not in self.diffs:
            self.diffs[key] = hunks(self.root, base, old, new)
        return self.diffs[key]


def dirty(root: Path) -> set[str]:
    # Every file the working tree or the index has otherwise than HEAD: changed, staged, deleted or untracked, a
    # renamed one under both its names.
    found: set[str] = set()
    entries = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all").decode(errors="surrogateescape")
    fields = entries.split("\0")
    index = 0
    while index < len(fields) and fields[index]:
        found.add(fields[index][3:])
        if fields[index][0] in "RC":
            index += 1
            found.add(fields[index])
        index += 1
    return found
