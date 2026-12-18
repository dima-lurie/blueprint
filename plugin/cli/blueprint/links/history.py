import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from blueprint.cli.reply import ErrorCode, RefusalError

# git's own settings fixed, so that no setting of the user's changes what it answers (links:D033): which lines blame
# pairs up, how renames are found, whether a log shows signatures, and how a path is written or matched.
GIT = [
    "git",
    "--literal-pathspecs",
    "-c",
    "core.quotePath=false",
    "-c",
    "diff.renames=true",
    "-c",
    "diff.indentHeuristic=true",
    "-c",
    "log.showSignature=false",
]
RENAMES = ["--no-ext-diff", "--no-textconv", "--no-relative", "-M", "-l32767"]
BLAME = ["blame", "--porcelain", "--diff-algorithm=myers", "--no-ignore-revs-file"]
# A line of blame's porcelain output that starts a line of the file: the commit, its line there, and its line now.
BLAMED = re.compile(rb"^([0-9a-f]{40,64}) (\d+) (\d+)(?: \d+)?$")


@dataclass(frozen=True)
class Change:
    # What became of a file since the baseline: its path now, or None when it was deleted.
    now: str | None


def git(root: Path, *args: str, allowed: frozenset[int] = frozenset({0})) -> subprocess.CompletedProcess[bytes]:
    result = subprocess.run(
        [*GIT, *args],
        cwd=root,
        capture_output=True,
        env=os.environ | {"LC_ALL": "C", "TZ": "UTC"},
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
    # For each file, the commit that last wrote it as HEAD has it (links:D008). A rename counts as a write, as the
    # file at its new path was written then, and so does a merge that leaves it unlike its first parent's.
    if not paths or not has_commits(root):
        return {}
    args = ["log", "--topo-order", "--no-renames", "--diff-merges=first-parent", "--format=commit:%H"]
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


def from_base(root: Path, base: str, target: str | None, path: str, contents: str | None) -> dict[int, int]:
    # git blame, from base to the commit target or, for None, to the working tree, as path has it there: for each
    # line base had, where it is now; a line edited or removed since is not among them (links:D006). Only the lines
    # blame gives to base itself count: a line it gives another commit was written after base.
    tip = "HEAD" if target is None else target
    args = [*BLAME, *(["--contents", contents] if contents is not None else []), f"{base}..{tip}", "--", path]
    found: dict[int, int] = {}
    for line in git(root, *args).stdout.split(b"\n"):
        match = BLAMED.match(line)
        if match and match[1].decode() == base:
            found[int(match[2])] = int(match[3])
    return found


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
    out = git(root, "show", "-s", "--format=%H%x00%s", commit).stdout.decode(errors="replace").rstrip("\n")
    id_, _, subject = out.partition("\0")
    return Commit(id_, subject)


@dataclass
class Cache:
    # What git has answered, kept for the rest of a check: many units share a baseline and a file.
    root: Path
    changed: dict[tuple[str, str | None], dict[str, Change]] = field(default_factory=dict)
    blamed: dict[tuple[str, str | None, str, str | None], dict[int, int]] = field(default_factory=dict)
    files: dict[tuple[str | None, str], bytes | None] = field(default_factory=dict)

    def changes(self, base: str, target: str | None) -> dict[str, Change]:
        key = (base, target)
        if key not in self.changed:
            self.changed[key] = changes(self.root, base, target)
        return self.changed[key]

    def from_base(self, base: str, target: str | None, path: str, contents: str | None) -> dict[int, int]:
        key = (base, target, path, contents)
        if key not in self.blamed:
            self.blamed[key] = from_base(self.root, base, target, path, contents)
        return self.blamed[key]

    def read(self, target: str | None, path: str) -> bytes | None:
        key = (target, path)
        if key not in self.files:
            self.files[key] = read(self.root, target, path)
        return self.files[key]
