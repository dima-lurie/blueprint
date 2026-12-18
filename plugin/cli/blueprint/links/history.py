import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from blueprint.cli.reply import ErrorCode, RefusalError

# git's own settings fixed, so that no setting of the user's changes what it answers (links:D033): how renames are
# found, which lines a hunk holds, whether a log shows signatures, and how a path is written or matched.
GIT = [
    "git",
    "--literal-pathspecs",
    "-c",
    "core.quotePath=false",
    "-c",
    "diff.renames=true",
    "-c",
    "log.showSignature=false",
]
# The variables that would turn the literal paths into patterns, or refuse --literal-pathspecs.
PATTERN_VARIABLES = ("GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS", "GIT_LITERAL_PATHSPECS")
RENAMES = ["--no-ext-diff", "--no-textconv", "--no-relative", "-M", "-l32767"]
HUNKS = [
    *RENAMES,
    "--no-color",
    "--text",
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


@dataclass(frozen=True)
class Change:
    # What became of a file since the baseline: its path now, or None when it was deleted.
    now: str | None


def git(root: Path, *args: str, allowed: frozenset[int] = frozenset({0})) -> subprocess.CompletedProcess[bytes]:
    result = subprocess.run(
        [*GIT, *args],
        cwd=root,
        capture_output=True,
        env={key: value for key, value in os.environ.items() if key not in PATTERN_VARIABLES}
        | {"LC_ALL": "C", "TZ": "UTC"},
        check=False,
    )
    if result.returncode not in allowed:
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            f"git {args[0]} failed: {result.stderr.decode(errors='replace').strip()}",
            "Run the command in a git repository, where git works.",
        )
    return result


def check_full_history(root: Path) -> None:
    # A shallow clone has lost the commits a baseline may be, and would answer otherwise than a full one.
    if git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == b"true":
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            "This clone is shallow, so the commits the links files were last written in may be missing from it.",
            "Fetch the whole history, with `git fetch --unshallow`, or in CI with a checkout of fetch-depth 0, then "
            "run the check again.",
        )


def has_commits(root: Path) -> bool:
    return git(root, "rev-parse", "--verify", "--quiet", "HEAD", allowed=frozenset({0, 1})).returncode == 0


def last_written(root: Path, paths: list[str]) -> dict[str, str]:
    # For each file, the commit that last wrote it as HEAD has it, as git log finds it (links:D008, D038): a merge
    # that took the file from one parent leads to the commit that wrote it there, and a merge counts itself only
    # when it leaves the file unlike every parent's. A rename counts as a write, as the file at its new path was
    # written then.
    if not paths or not has_commits(root):
        return {}
    args = ["log", "--topo-order", "--no-renames", "--diff-merges=dense-combined", "--format=commit:%H"]
    out = git(root, *args, "--name-only", "-z", "HEAD", "--", *paths).stdout
    found: dict[str, str] = {}
    commit = ""
    for entry in out.decode(errors="surrogateescape").split("\0"):
        # Each commit's line, then the files it wrote; every path asked for starts with the records folder, so none
        # starts as a commit's line does.
        name = entry.strip("\n")
        if name.startswith("commit:"):
            commit = name.removeprefix("commit:")
        elif name:
            found.setdefault(name, commit)
    return found


def changes(root: Path, base: str, target: str | None) -> dict[str, Change]:
    # The files changed since base, in the commit target or, for None, the working tree, by their path at base.
    out = git(root, "diff", *RENAMES, "--name-status", "-z", base, *([target] if target else []), "--").stdout
    fields = out.decode(errors="surrogateescape").split("\0")
    found: dict[str, Change] = {}
    index = 0
    while index < len(fields) and fields[index]:
        status = fields[index]
        if status[0] in "RC":
            # Only a rename moves a file; a copy leaves it where it was.
            if status[0] == "R":
                found[fields[index + 1]] = Change(fields[index + 2])
            index += 3
            continue
        found[fields[index + 1]] = Change(None if status[0] == "D" else fields[index + 1])
        index += 2
    return found


def hunks(root: Path, base: str, target: str | None, old: str, new: str) -> list[Hunk]:
    # The hunks of the diff of one file, from base to the commit target or, for None, to the working tree.
    args = ["diff", *HUNKS, base, *([target] if target else []), "--", old, *([new] if new != old else [])]
    found = []
    for line in git(root, *args).stdout.splitlines():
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


def read(root: Path, target: str | None, path: str) -> bytes | None:
    # A file as the commit target or, for None, the working tree holds it; None when it holds no such file.
    if target is None:
        found = root / path
        return found.read_bytes() if found.is_file() and not found.is_symlink() else None
    result = git(root, "cat-file", "blob", f"{target}:{path}", allowed=frozenset({0, 128}))
    return result.stdout if result.returncode == 0 else None


def commits_between(root: Path, base: str, paths: list[str]) -> list[str]:
    # The commits after base up to HEAD that descend from it and touch the paths, oldest first.
    args = ["rev-list", "--reverse", "--topo-order", "--ancestry-path", f"{base}..HEAD", "--", *paths]
    return git(root, *args).stdout.decode().split()


@dataclass(frozen=True)
class Commit:
    id: str
    subject: str


def described(root: Path, commit: str) -> Commit:
    out = (
        git(root, "show", "-s", "--encoding=UTF-8", "--format=%H%x00%s", commit)
        .stdout.decode(errors="replace")
        .rstrip("\n")
    )
    id_, _, subject = out.partition("\0")
    return Commit(id_, subject)


@dataclass
class Cache:
    # What git has answered, kept for the rest of a check: many units share a baseline and a file.
    root: Path
    changed: dict[tuple[str, str | None], dict[str, Change]] = field(default_factory=dict)
    diffs: dict[tuple[str, str | None, str, str], list[Hunk]] = field(default_factory=dict)
    files: dict[tuple[str | None, str], bytes | None] = field(default_factory=dict)

    def changes(self, base: str, target: str | None) -> dict[str, Change]:
        key = (base, target)
        if key not in self.changed:
            self.changed[key] = changes(self.root, base, target)
        return self.changed[key]

    def hunks(self, base: str, target: str | None, old: str, new: str) -> list[Hunk]:
        key = (base, target, old, new)
        if key not in self.diffs:
            self.diffs[key] = hunks(self.root, base, target, old, new)
        return self.diffs[key]

    def read(self, target: str | None, path: str) -> bytes | None:
        key = (target, path)
        if key not in self.files:
            self.files[key] = read(self.root, target, path)
        return self.files[key]
