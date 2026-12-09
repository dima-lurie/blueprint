import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import claude_check
from claude_check import GitHub, execute

pytestmark = pytest.mark.usefixtures("isolated_claude")

# A stand-in for claude: --version prints a version; a session writes sessions/<pid>.json as Claude Code does,
# creating the folder on a fresh machine, waits for its standard input to close, removes the file and exits.
# FAKE_CLAUDE changes one step.
FAKE = """
import json, os, subprocess, sys, time
mode = os.environ.get("FAKE_CLAUDE", "")
if sys.argv[1:] == ["--version"]:
    print("" if mode == "no-version" else "2.1.400 (Claude Code)")
    sys.exit(3 if mode == "no-version" else 0)
if mode == "fail-at-once":
    print("no credentials", file=sys.stderr)
    sys.exit(1)
assert "CLAUDE_CODE_SESSION_ID" not in os.environ
assert "--model" not in sys.argv  # no prompt is sent, so no model is chosen
folder = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "sessions")
session = sys.argv[sys.argv.index("--session-id") + 1]
mine = os.path.join(folder, f"{os.getpid()}.json")
started = subprocess.run(
    ["ps", "-p", str(os.getpid()), "-o", "lstart="], capture_output=True, text=True,
    env={**os.environ, "LC_ALL": "C", "TZ": "UTC"},
).stdout.strip()
version = "2.1.1" if mode == "old" else "2.1.400"
facts = {"sessionId": session, "pid": os.getpid(), "procStart": started, "version": version}
if mode != "no-file":
    time.sleep(0.5)  # start-up: on a fresh machine the check polls before the folder exists
    os.makedirs(folder, exist_ok=True)
    with open(mine, "w") as f:
        json.dump(facts, f)
assert sys.stdin.read() == ""
if mode == "hang":
    time.sleep(60)
if mode != "no-file":
    os.remove(mine)
if mode == "fail-after":
    print("overloaded", file=sys.stderr)
    sys.exit(2)
"""


@pytest.fixture
def fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    claude = bin_dir / "claude"
    claude.write_text(f"#!{sys.executable}\n{FAKE}")
    claude.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    monkeypatch.setattr(claude_check, "SHOW_LIMIT", 5.0)
    monkeypatch.setattr(claude_check, "EXIT_LIMIT", 5.0)


def run_check(tmp_path: Path, mode: str = "", monkeypatch: pytest.MonkeyPatch | None = None) -> dict:
    if monkeypatch is not None:
        monkeypatch.setenv("FAKE_CLAUDE", mode)
    return execute(["run"], tmp_path)


@pytest.mark.usefixtures("fake_claude")
def test_run_sees_the_session_run_then_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # A session started from a Claude Code session would otherwise take the parent's id.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "parent")
    reply = run_check(tmp_path)
    assert reply["ok"] is True, reply
    assert reply["version"] == "2.1.400"
    assert reply["after_exit"] == "gone"
    assert not list((claude_check.issue.claude_dir() / "sessions").glob("*.json"))


@pytest.mark.usefixtures("fake_claude")
def test_run_on_a_machine_where_claude_never_ran(tmp_path: Path, isolated_claude: Path) -> None:
    (isolated_claude / "sessions").rmdir()
    assert execute(["run"], tmp_path)["ok"] is True


@pytest.mark.usefixtures("fake_claude")
@pytest.mark.parametrize(
    ("mode", "code", "unread"),
    [
        ("old", "unsupported_claude", True),
        ("no-file", "not_active", True),
        ("fail-at-once", "claude_failed", False),
        ("fail-after", "claude_failed", False),
        ("hang", "claude_failed", False),
    ],
)
def test_run_fails_with_the_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, code: str, unread: bool
) -> None:
    if mode == "no-file":
        monkeypatch.setattr(claude_check, "SHOW_LIMIT", 1.0)
    if mode == "hang":
        monkeypatch.setattr(claude_check, "EXIT_LIMIT", 1.0)
    reply = run_check(tmp_path, mode, monkeypatch)
    assert reply["ok"] is False
    assert reply["error"] == code, reply
    assert reply["unread"] is unread
    assert reply["version"] == "2.1.400"
    assert reply["hint"]


@pytest.mark.usefixtures("fake_claude")
def test_run_fails_when_the_session_still_runs_after_exit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claude_check, "state_of", lambda session: claude_check.SessionState.ACTIVE)
    reply = run_check(tmp_path)
    assert (reply["error"], reply["unread"]) == ("still_active", True)


@pytest.mark.usefixtures("fake_claude")
def test_run_fails_when_claude_gives_no_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    reply = run_check(tmp_path, "no-version", monkeypatch)
    assert (reply["error"], reply["unread"]) == ("claude_failed", False)
    assert "version" not in reply


def test_run_fails_without_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    reply = execute(["run"], tmp_path)
    assert reply["error"] == "claude_failed"


@pytest.mark.usefixtures("fake_claude")
def test_run_fails_when_ps_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(pid: int) -> str:
        raise claude_check.CommandFailedError(["ps"], "no ps")

    monkeypatch.setattr(claude_check.issue, "process_started", broken)
    reply = run_check(tmp_path)
    assert reply["error"] == "command_failed"


def test_a_crash_is_internal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def crash() -> str:
        raise KeyError("x")

    monkeypatch.setattr(claude_check, "claude_version", crash)
    assert execute(["run"], tmp_path)["error"] == "internal"


@pytest.mark.parametrize("argv", [[], ["run", "extra"], ["report", "extra"], ["status"]])
def test_usage(tmp_path: Path, argv: list[str]) -> None:
    assert execute(argv, tmp_path)["error"] == "usage"


def test_main_prints_one_object(tmp_path: Path) -> None:
    script = Path(claude_check.__file__)
    proc = subprocess.run([sys.executable, str(script), "bogus"], capture_output=True, text=True, check=False)
    assert proc.returncode == 1
    assert json.loads(proc.stdout)["error"] == "usage"


@dataclass
class FakeGitHub(GitHub):
    open_issues: dict[int, list[str]] = field(default_factory=dict)  # each open issue's body and comments
    titles: dict[int, str] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)

    def find_open(self, title: str) -> int | None:
        return next((n for n, t in self.titles.items() if t == title), None)

    def texts(self, n: int) -> list[str]:
        return self.open_issues[n]

    def create(self, title: str, body: str) -> int:
        n = 100 + len(self.titles)
        self.titles[n] = title
        self.open_issues[n] = [body]
        self.calls.append(f"create {n}")
        return n

    def comment(self, n: int, body: str) -> None:
        self.open_issues[n].append(body)
        self.calls.append(f"comment {n}")


FAILED = {
    "ok": False,
    "version": "2.1.400",
    "error": "not_active",
    "unread": True,
    "message": "issue.py gives session x as gone",
    "hint": "update",
}


@pytest.fixture
def in_actions(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_RUN_ID", "9")
    monkeypatch.delenv("GITHUB_RUN_ATTEMPT", raising=False)
    return "https://github.com/o/r/actions/runs/9/attempts/1"


def report(tmp_path: Path, gh: FakeGitHub, reply: object) -> dict:
    text = reply if isinstance(reply, str) else json.dumps(reply)
    return execute(["report"], tmp_path, read_stdin=lambda: text, gh=gh)


def test_report_files_nothing_when_the_check_passed(tmp_path: Path) -> None:
    gh = FakeGitHub()
    assert report(tmp_path, gh, {"ok": True, "version": "2.1.400"}) == {"ok": True, "issue": None, "action": "none"}
    assert gh.calls == []


def test_report_opens_an_issue_naming_the_version(tmp_path: Path, in_actions: str) -> None:
    gh = FakeGitHub()
    reply = report(tmp_path, gh, FAILED)
    assert reply == {"ok": True, "issue": 100, "action": "created"}
    body = gh.open_issues[100][0]
    assert body.startswith("### What and why\n")
    assert "Claude Code 2.1.400: `not_active`" in body
    assert in_actions in body


def test_report_comments_on_the_open_issue_once_per_run(
    tmp_path: Path, in_actions: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    gh = FakeGitHub(open_issues={7: ["first"]}, titles={7: claude_check.TITLE})
    assert report(tmp_path, gh, FAILED)["action"] == "commented"
    assert in_actions in gh.open_issues[7][1]
    assert report(tmp_path, gh, FAILED) == {"ok": True, "issue": 7, "action": "none"}
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    assert report(tmp_path, gh, FAILED)["action"] == "commented"
    assert gh.calls == ["comment 7", "comment 7"]


def test_report_outside_actions_names_no_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
    gh = FakeGitHub(open_issues={7: ["first"]}, titles={7: claude_check.TITLE})
    assert report(tmp_path, gh, FAILED)["action"] == "commented"
    assert report(tmp_path, gh, {**FAILED, "version": None})["action"] == "commented"
    assert gh.open_issues[7][2] == (
        f"Failed again with a Claude Code that gave no version: `not_active`\n\n```text\n{FAILED['message']}\n```"
    )


@pytest.mark.parametrize("text", ["not json", "[]", json.dumps({"ok": False, "version": "1"})])
def test_report_refuses_what_is_not_a_reply(tmp_path: Path, text: str) -> None:
    assert report(tmp_path, FakeGitHub(), text)["error"] == "usage"


def test_github_runs_gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    listed = [
        {"number": 3, "title": "other"},
        {"number": 4, "title": claude_check.TITLE, "pull_request": {}},
        {"number": 5, "title": claude_check.TITLE},
    ]
    answers = [
        json.dumps(listed),
        json.dumps({"body": "b", "comments": [{"body": "c"}]}),
        "https://github.com/o/r/issues/12\n",
        "",
    ]

    def fake_run(argv: list[str], cwd: Path) -> str:
        calls.append(argv)
        return answers[len(calls) - 1]

    monkeypatch.setattr(claude_check.issue, "run", fake_run)
    gh = GitHub(tmp_path)
    assert gh.find_open(claude_check.TITLE) == 5
    assert gh.texts(5) == ["b", "c"]
    assert gh.create("t", "b") == 12
    gh.comment(5, "c")
    query = "state=open&labels=chore&creator=github-actions%5Bbot%5D&per_page=100"
    assert calls == [
        ["gh", "api", f"repos/{{owner}}/{{repo}}/issues?{query}"],
        ["gh", "issue", "view", "5", "--json", "body,comments"],
        ["gh", "issue", "create", "--title", "t", "--label", "chore", "--body", "b"],
        ["gh", "issue", "comment", "5", "--body", "c"],
    ]
