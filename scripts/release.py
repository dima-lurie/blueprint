# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Release the plugin when its version changes on main.

    uv run scripts/release.py publish <commit> --before <sha>

`publish` is run by .github/workflows/release.yml on a push to main: when `version` in the plugin's
manifest differs between <sha> and <commit>, it tags <commit> `blueprint--v<version>`, fast-forwards the
branch `release` to it, and replies with the release notes: the PR titles on main since the previous tag,
grouped by type (E7). The workflow then creates the GitHub release. Running it again for one version is
harmless.

Prints one JSON object: {"ok": true, ...} or {"ok": false, "error", "message", "hint"}.
"""

import json
import re
import subprocess
import sys
from enum import StrEnum
from pathlib import Path
from typing import Any

import commits
from commits import Type

MANIFEST = "plugin/.claude-plugin/plugin.json"
TAG_PREFIX = "blueprint--v"
BRANCH = "release"
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
SHA = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
NO_COMMIT = re.compile(r"0+")  # the `before` of a push that created the branch
FIRST = (Type.FEAT, Type.FIX)
GROUPS = [*FIRST, *(t for t in Type if t not in FIRST)]
OTHER = "other"
USAGE = "Run `uv run scripts/release.py publish <commit> --before <sha>`, each a full commit id."
RERUN = "Rerunning the workflow is harmless once that is fixed."


class ErrorCode(StrEnum):
    USAGE = "usage"
    BAD_VERSION = "bad_version"
    VERSION_DOWN = "version_down"
    TAG_ELSEWHERE = "tag_elsewhere"
    NOT_FAST_FORWARD = "not_fast_forward"
    COMMAND_FAILED = "command_failed"
    INTERNAL = "internal"


class Action(StrEnum):
    CREATED = "created"
    FORWARDED = "forwarded"
    ALREADY_THERE = "already_there"


class RefusalError(Exception):
    def __init__(self, code: ErrorCode, message: str, hint: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


class CommandFailedError(Exception):
    def __init__(self, argv: list[str], stderr: str) -> None:
        super().__init__(f"{' '.join(argv)}: {stderr.strip()}")


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=self.path, capture_output=True, text=True, check=False)

    def git(self, *args: str) -> str:
        proc = self._run(*args)
        if proc.returncode != 0:
            raise CommandFailedError(["git", *args], proc.stderr or proc.stdout)
        return proc.stdout

    def oid(self, ref: str) -> str | None:
        proc = self._run("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        return proc.stdout.strip() if proc.returncode == 0 else None

    def is_ancestor(self, a: str, b: str) -> bool:
        return self._run("merge-base", "--is-ancestor", a, b).returncode == 0

    def manifest_version(self, commit: str) -> str | None:
        proc = self._run("show", f"{commit}:{MANIFEST}")
        if proc.returncode != 0:
            return None
        try:
            version = json.loads(proc.stdout).get("version")
        except (json.JSONDecodeError, AttributeError):
            return None
        return version if isinstance(version, str) else None


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    found = VERSION.fullmatch(text or "")
    return (int(found[1]), int(found[2]), int(found[3])) if found else None


def resolve(repo: Repo, sha: str) -> str:
    oid = repo.oid(sha)
    if oid is None:
        raise RefusalError(ErrorCode.USAGE, f"{sha} is not a commit of this repository.", USAGE)
    return oid


# The release before this one: the highest version tagged in the commit's history, other than its own tag.
def previous_tag(repo: Repo, commit: str, tag: str) -> str | None:
    names = repo.git("tag", "--list", f"{TAG_PREFIX}*", "--merged", commit).split()
    versions = {name: v for name in names if name != tag and (v := parse_version(name.removeprefix(TAG_PREFIX)))}
    return max(versions, key=versions.__getitem__, default=None)


def item(title: str) -> tuple[str, str]:
    try:
        subject = commits.parse(title)
    except commits.RefusalError:
        return OTHER, f"- {title}"
    if subject.merge or subject.type is None:
        return OTHER, f"- {title}"
    line = f"{subject.scope}: {subject.subject}" if subject.scope else str(subject.subject)
    return subject.type, f"- **Breaking:** {line}" if subject.breaking else f"- {line}"


def release_notes(titles: list[str], previous: str | None) -> str:
    groups: dict[str, list[str]] = {}
    for title in titles:
        group, line = item(title)
        groups.setdefault(group, []).append(line)
    since = f"Changes since {previous}." if previous else "The first release: every change so far."
    sections = [f"## {g}\n\n" + "\n".join(groups[g]) for g in [*GROUPS, OTHER] if g in groups]
    return "\n\n".join([since, *sections]) if sections else f"{since}\n\nNo changes."


def titles_since(repo: Repo, previous: str | None, commit: str) -> list[str]:
    # Every PR lands on main as one squash commit whose subject is the PR's title (E6, E7).
    span = f"{previous}..{commit}" if previous else commit
    return repo.git("log", "--first-parent", "--format=%s", span).splitlines()


def check_version(version: str | None, old: str | None, commit: str) -> str:
    number = parse_version(version)
    if version is None or number is None:
        raise RefusalError(
            ErrorCode.BAD_VERSION,
            f"`version` in {MANIFEST} at {commit[:12]} is {json.dumps(version)}, not <major>.<minor>.<patch>.",
            "Set it to a version such as 0.2.0 in a new PR; its merge runs the release again.",
        )
    old_number = parse_version(old)
    if old_number is not None and number < old_number:
        raise RefusalError(
            ErrorCode.VERSION_DOWN,
            f"The version went down, from {old} to {version}; a release only moves it up.",
            f"Set `version` in {MANIFEST} above {old} in a new PR.",
        )
    return version


def tag_action(repo: Repo, tag: str, commit: str) -> Action:
    tagged = repo.oid(f"refs/tags/{tag}")
    if tagged is None:
        return Action.CREATED
    if tagged != commit:
        raise RefusalError(
            ErrorCode.TAG_ELSEWHERE,
            f"The tag {tag} already marks {tagged[:12]}, not {commit[:12]}.",
            "A released version is never moved. Raise `version` in a new PR to release this commit.",
        )
    return Action.ALREADY_THERE


def branch_action(repo: Repo, commit: str) -> Action:
    tip = repo.oid(f"refs/remotes/origin/{BRANCH}")
    if tip is None:
        return Action.CREATED
    # A rerun, or a run that waited while a later release moved the branch past this commit.
    if repo.is_ancestor(commit, tip):
        return Action.ALREADY_THERE
    if repo.is_ancestor(tip, commit):
        return Action.FORWARDED
    raise RefusalError(
        ErrorCode.NOT_FAST_FORWARD,
        f"The branch {BRANCH} is at {tip[:12]}, which {commit[:12]} does not build on; moving it would not be a "
        "fast-forward.",
        f"Find how {BRANCH} got commits that are not on main, and point it back at a commit of main by hand. {RERUN}",
    )


def publish(repo: Repo, commit_arg: str, before: str) -> dict[str, Any]:
    commit = resolve(repo, commit_arg)
    # The path filter fires on any change to the manifest; only a change of its version is a release.
    new = repo.manifest_version(commit)
    old = None if NO_COMMIT.fullmatch(before) else repo.manifest_version(resolve(repo, before))
    if new == old:
        return {"version": new, "changed": False}
    version = check_version(new, old, commit)
    # The state of origin as it is now, not as the checkout found it.
    repo.git("fetch", "--quiet", "--prune", "--tags", "origin")
    tag = f"{TAG_PREFIX}{version}"
    tagged = tag_action(repo, tag, commit)
    moved = branch_action(repo, commit)
    previous = previous_tag(repo, commit, tag)
    notes = release_notes(titles_since(repo, previous, commit), previous)
    # Everything is checked; now the writes. One atomic push: origin takes the tag and the branch, or neither.
    if tagged is Action.CREATED:
        repo.git("tag", tag, commit)
    refs = [f"refs/tags/{tag}:refs/tags/{tag}"]
    if moved is not Action.ALREADY_THERE:
        refs.append(f"{commit}:refs/heads/{BRANCH}")
    repo.git("push", "--quiet", "--atomic", "origin", *refs)
    return {
        "version": version,
        "changed": True,
        "commit": commit,
        "tag": tag,
        "tag_action": tagged,
        "branch_action": moved,
        "previous_tag": previous,
        "title": f"blueprint {version}",
        "notes": notes,
    }


def dispatch(argv: list[str], cwd: Path) -> dict[str, Any]:
    match argv:
        case ["publish", commit, "--before", before] if SHA.fullmatch(commit) and (
            SHA.fullmatch(before) or NO_COMMIT.fullmatch(before)
        ):
            return publish(Repo(cwd), commit, before)
        case _:
            raise RefusalError(ErrorCode.USAGE, "Unknown arguments.", USAGE)


def execute(argv: list[str], cwd: Path) -> dict[str, Any]:
    try:
        return {"ok": True, **dispatch(argv, cwd)}
    except RefusalError as e:
        return {"ok": False, "error": e.code, "message": e.message, "hint": e.hint}
    except CommandFailedError as e:
        return {"ok": False, "error": ErrorCode.COMMAND_FAILED, "message": str(e), "hint": f"Read git's error. {RERUN}"}
    except Exception as e:  # the caller gets an envelope, never a traceback
        return {
            "ok": False,
            "error": ErrorCode.INTERNAL,
            "message": f"{type(e).__name__}: {e}",
            "hint": "This is a bug in scripts/release.py.",
        }


def main() -> int:
    result = execute(sys.argv[1:], Path.cwd())
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
