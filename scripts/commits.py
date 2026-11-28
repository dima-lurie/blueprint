# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check that commit messages and PR titles are Conventional Commits (agent-contracts/env.md E7).

    uv run scripts/commits.py message <file>
    uv run scripts/commits.py pr <number>

`message` judges a commit message (the hook .githooks/commit-msg). `pr` judges a pull request
through the GitHub API (the check .github/workflows/commit-format.yml): its title, its commits,
and that a `feat` or `fix` PR changes plugin/.

Prints one JSON object: {"ok": true, ...} or {"ok": false, "error", "message", "hint"}. A PR
refused for several reasons gives the first in that envelope and all of them under `problems`.
"""

import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class Type(StrEnum):
    FEAT = "feat"
    FIX = "fix"
    REFACTOR = "refactor"
    DOCS = "docs"
    TEST = "test"
    CI = "ci"
    CHORE = "chore"


class ErrorCode(StrEnum):
    USAGE = "usage"
    NO_FILE = "no_file"
    NO_MESSAGE = "no_message"
    NOT_CONVENTIONAL = "not_conventional"
    UNKNOWN_TYPE = "unknown_type"
    BAD_SCOPE = "bad_scope"
    NO_PLUGIN_CHANGE = "no_plugin_change"
    COMMAND_FAILED = "command_failed"
    INTERNAL = "internal"


TYPES = ", ".join(Type)
FORM = "<type>(<scope>)!: <subject>"
EXAMPLE = "for example `fix(cli): refuse an empty name`"
# The parts are matched loosely, so a wrong type or scope gets its own refusal.
SUBJECT = re.compile(r"(?P<type>[^\s():!]+)(\((?P<scope>[^()]*)\))?(?P<breaking>!)?: (?P<subject>\S.*)")
SCOPE = re.compile(r"[a-z0-9._/-]+")
# The openings git gives a merge commit's message; any other subject is judged, `Merge the parsers` too.
MERGE = re.compile(r"Merge (branch|branches|tag|tags|commit|commits|remote-tracking branch|remote-tracking branches) ")
# A commit is judged only if its own tree has the hook: commits made before the rule cannot be reworded (E6).
HOOK = ".githooks/commit-msg"
PLUGIN = "plugin/"
USAGE = "Run `uv run scripts/commits.py message <file>` or `uv run scripts/commits.py pr <number>`."


class RefusalError(Exception):
    def __init__(self, code: ErrorCode, message: str, hint: str, problems: list["RefusalError"] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.problems = problems or []

    def envelope(self) -> dict[str, Any]:
        return {"ok": False, "error": self.code, "message": self.message, "hint": self.hint}


class CommandFailedError(Exception):
    def __init__(self, argv: list[str], stderr: str) -> None:
        super().__init__(f"{' '.join(argv)}: {stderr.strip()}")


@dataclass(frozen=True)
class Subject:
    merge: bool
    type: Type | None = None
    scope: str | None = None
    breaking: bool = False
    subject: str | None = None


def first_line(message: str) -> str:
    """The subject: the first line with text. git keeps a `#` line unless the editor ran, so it is not skipped."""
    lines = [line.rstrip() for line in message.splitlines() if line.strip()]
    if all(line.startswith("#") for line in lines):  # nothing, or only what git may strip as comments
        raise RefusalError(
            ErrorCode.NO_MESSAGE,
            "The commit message has no subject: it is empty, or every line starts with `#`.",
            f"Write a subject as {FORM}, {EXAMPLE}.",
        )
    return lines[0]


def parse(line: str) -> Subject:
    if MERGE.match(line):
        return Subject(merge=True)
    found = SUBJECT.fullmatch(line)
    if found is None:
        raise RefusalError(
            ErrorCode.NOT_CONVENTIONAL,
            f"`{line}` is not a Conventional Commit.",
            f"Write it as {FORM}, {EXAMPLE}. The type is one of: {TYPES}. The scope and the `!` are optional.",
        )
    if found["type"] not in Type:
        raise RefusalError(
            ErrorCode.UNKNOWN_TYPE,
            f"`{found['type']}` is not a commit type.",
            f"Use one of: {TYPES}. `feat` and `fix` are for a change to the plugin; repo tooling is `chore`.",
        )
    scope = found["scope"]
    if scope is not None and not SCOPE.fullmatch(scope):
        raise RefusalError(
            ErrorCode.BAD_SCOPE,
            f"`{scope}` is not a scope.",
            "A scope is lowercase letters, digits and `.`, `_`, `/` or `-`, for example `(cli)`; or leave it out.",
        )
    return Subject(False, Type(found["type"]), scope, found["breaking"] is not None, found["subject"])


def check_message(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise RefusalError(ErrorCode.NO_FILE, f"{path} is not a file.", "Pass the file that holds the commit message.")
    return asdict(parse(first_line(path.read_text(encoding="utf-8", errors="replace"))))


@dataclass(frozen=True)
class Commit:
    sha: str
    message: str
    parents: int


# The pull requests of the current repository: gh takes it from GH_REPO, or else from the git remote.
class GitHub:
    def _gh(self, *args: str) -> str:
        argv = ["gh", *args]
        proc = subprocess.run(argv, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise CommandFailedError(argv, proc.stderr or proc.stdout)
        return proc.stdout

    def _each(self, endpoint: str, jq: str) -> list[dict[str, Any]]:
        out = self._gh("api", "--paginate", f"repos/{{owner}}/{{repo}}/{endpoint}?per_page=100", "--jq", f".[] | {jq}")
        # One JSON value per line. Only "\n" ends one: gh prints U+0085 raw, and splitlines would cut there.
        return [json.loads(line) for line in out.split("\n") if line]

    def title(self, n: int) -> str:
        return json.loads(self._gh("api", f"repos/{{owner}}/{{repo}}/pulls/{n}", "--jq", "{title}"))["title"]

    def commits(self, n: int) -> list[Commit]:
        found = self._each(f"pulls/{n}/commits", "{sha, message: .commit.message, parents: (.parents | length)}")
        return [Commit(c["sha"], c["message"], c["parents"]) for c in found]

    # A renamed file counts under its old name too: moving a file out of plugin/ changes plugin/.
    def files(self, n: int) -> list[str]:
        found = self._each(f"pulls/{n}/files", "{filename, previous_filename}")
        return [name for f in found for name in (f["filename"], f.get("previous_filename")) if name]

    def has_hook(self, sha: str) -> bool:
        query = (
            "query($owner: String!, $name: String!, $expression: String!) "
            "{ repository(owner: $owner, name: $name) { object(expression: $expression) { oid } } }"
        )
        out = self._gh(
            "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
            "-f", f"query={query}", "-f", f"expression={sha}:{HOOK}",
        )  # fmt: skip
        return json.loads(out)["data"]["repository"]["object"] is not None


def edit_title(n: int) -> str:
    return f"Edit the title with `gh pr edit {n} --title '<title>'`; no push is needed."


def judge_title(n: int, title: str) -> Subject:
    try:
        subject = parse(title)
    except RefusalError as e:
        raise RefusalError(e.code, f"The PR title: {e.message}", f"{e.hint} {edit_title(n)}") from e
    if subject.merge:  # the title becomes the commit on main, so it is never exempt as a merge
        raise RefusalError(
            ErrorCode.NOT_CONVENTIONAL,
            f"The PR title: `{title}` is not a Conventional Commit; a PR title is never exempt as a merge.",
            f"Write it as {FORM}, {EXAMPLE}. The type is one of: {TYPES}. {edit_title(n)}",
        )
    return subject


@dataclass
class Commits:
    judged: int = 0
    merges: list[str] = field(default_factory=list)
    before_rule: list[str] = field(default_factory=list)


def judge_one_parent(message: str) -> None:
    subject = first_line(message)
    if parse(subject).merge:  # one parent, so not a merge, whatever its message says
        raise RefusalError(
            ErrorCode.NOT_CONVENTIONAL,
            f"`{subject}` is not a Conventional Commit; a commit with one parent is not a merge.",
            f"Write it as {FORM}, {EXAMPLE}. The type is one of: {TYPES}.",
        )


def judge_commits(gh: GitHub, n: int, problems: list[RefusalError]) -> Commits:
    seen = Commits()
    for commit in gh.commits(n):
        if commit.parents > 1:
            seen.merges.append(commit.sha)
            continue
        try:
            judge_one_parent(commit.message)
        except RefusalError as e:
            if not gh.has_hook(commit.sha):  # only a failing commit is looked up
                seen.before_rule.append(commit.sha)
                continue
            problems.append(
                RefusalError(
                    e.code,
                    f"Commit {commit.sha[:7]}: {e.message}",
                    f"{e.hint} A pushed commit is reworded only by a force-push, which E6 forbids: "
                    "ask the user how to go on.",
                )
            )
        seen.judged += 1
    return seen


def judge_files(gh: GitHub, n: int, subject: Subject) -> None:
    if subject.type not in {Type.FEAT, Type.FIX} or any(name.startswith(PLUGIN) for name in gh.files(n)):
        return
    raise RefusalError(
        ErrorCode.NO_PLUGIN_CHANGE,
        f"The PR is titled `{subject.type}` but changes nothing under {PLUGIN}.",
        "`feat` and `fix` are for a change to the plugin; use the type of what it changes "
        f"(chore, ci, docs, test or refactor). {edit_title(n)}",
    )


def check_pr(gh: GitHub, n: int) -> dict[str, Any]:
    problems: list[RefusalError] = []
    subject: Subject | None = None
    try:
        subject = judge_title(n, gh.title(n))
    except RefusalError as e:
        problems.append(e)
    commits = judge_commits(gh, n, problems)
    if subject is not None:
        try:
            judge_files(gh, n, subject)
        except RefusalError as e:
            problems.append(e)
    if problems or subject is None:
        first = problems[0]
        raise RefusalError(first.code, first.message, first.hint, problems)
    return {"pr": n, "title": asdict(subject), "commits": asdict(commits)}


def dispatch(argv: list[str], gh: GitHub | None) -> dict[str, Any]:
    match argv:
        case ["message", path]:
            return check_message(Path(path))
        case ["pr", n] if re.fullmatch(r"[1-9][0-9]*", n):
            return check_pr(gh or GitHub(), int(n))
        case _:
            raise RefusalError(ErrorCode.USAGE, "Unknown arguments.", USAGE)


def execute(argv: list[str], gh: GitHub | None = None) -> dict[str, Any]:
    try:
        return {"ok": True, **dispatch(argv, gh)}
    except RefusalError as e:
        reply = e.envelope()
        if e.problems:
            reply["problems"] = [{"error": p.code, "message": p.message, "hint": p.hint} for p in e.problems]
        return reply
    except CommandFailedError as e:
        return {
            "ok": False,
            "error": ErrorCode.COMMAND_FAILED,
            "message": str(e),
            "hint": "Reading the PR from GitHub failed. Check that gh is logged in and the PR exists, then run again.",
        }
    except Exception as e:  # the caller gets an envelope, never a traceback
        return {
            "ok": False,
            "error": ErrorCode.INTERNAL,
            "message": f"{type(e).__name__}: {e}",
            "hint": "This is a bug in scripts/commits.py.",
        }


def main() -> int:
    result = execute(sys.argv[1:])
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
