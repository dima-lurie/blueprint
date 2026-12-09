# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check that issue.py reads the session files of the Claude Code on this machine (issue #194).

    python3 scripts/claude_check.py run
    python3 scripts/claude_check.py report < reply.json

run starts claude -p, held open on its standard input and sent no prompt, so no model is called and no key is
needed, and checks that issue.py sees the session as running while it runs and no longer once it exits. report
reads the reply of run and, when it failed, opens or updates the issue that says so.
.github/workflows/claude-check.yml runs both each day against the latest Claude Code.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Any

import issue
from issue import Claim, CommandFailedError, RefusalError, SessionState


class ErrorCode(StrEnum):
    USAGE = "usage"
    CLAUDE_FAILED = "claude_failed"
    NOT_ACTIVE = "not_active"
    STILL_ACTIVE = "still_active"
    UNSUPPORTED_CLAUDE = "unsupported_claude"
    COMMAND_FAILED = "command_failed"
    INTERNAL = "internal"


# The failures that say the files are not read as issue.py reads them; the others say the check did not run.
UNREAD = frozenset({ErrorCode.NOT_ACTIVE, ErrorCode.STILL_ACTIVE, ErrorCode.UNSUPPORTED_CLAUDE})


class CheckError(Exception):
    def __init__(self, code: ErrorCode, message: str, hint: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


# How long the session may take to show as running, and to exit once its input closes, in seconds.
SHOW_LIMIT = 60.0
EXIT_LIMIT = 60.0
POLL = 0.2
# A session started from inside another would take its id or refuse to start; the check runs on its own.
PARENT_VARIABLES = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT")
FIX_HINT = "update running_sessions in scripts/issue.py to read this version's files"
# One title for every failure: the error in the body says whether issue.py or Claude Code itself failed.
TITLE = "CI: the daily check of the latest Claude Code's session files fails"


def claude_version() -> str:
    argv = ["claude", "--version"]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    except OSError as e:
        raise CheckError(ErrorCode.CLAUDE_FAILED, f"claude cannot be run: {e}", "install Claude Code") from e
    if proc.returncode != 0 or not proc.stdout.strip():
        msg = f"claude --version failed: {(proc.stderr or proc.stdout).strip()}"
        raise CheckError(ErrorCode.CLAUDE_FAILED, msg, "install Claude Code")
    return proc.stdout.split()[0]


def state_of(session: str) -> SessionState:
    """The session's state as issue.py gives it for the holder of a claim."""
    return issue.liveness(Claim(session, issue.now()))["state"]


def wait_until_active(proc: subprocess.Popen[str], session: str, errors: Path) -> float:
    started = time.monotonic()
    while (waited := time.monotonic() - started) < SHOW_LIMIT:
        # On a machine where Claude Code never ran, the session creates the folder: until then it has not started.
        started_up = (issue.claude_dir() / "sessions").is_dir()
        if started_up and state_of(session) == SessionState.ACTIVE:
            return round(waited, 1)
        if proc.poll() is not None:
            msg = f"claude exited with {proc.returncode} before issue.py saw its session run: {read(errors)}"
            raise CheckError(ErrorCode.CLAUDE_FAILED, msg, "read the error; rerun if it stays")
        time.sleep(POLL)
    msg = f"issue.py did not see session {session} run within {SHOW_LIMIT:.0f} seconds"
    raise CheckError(ErrorCode.NOT_ACTIVE, msg, FIX_HINT)


def read(errors: Path) -> str:
    return errors.read_text(encoding="utf-8", errors="replace").strip()


def check() -> dict[str, Any]:
    # In a folder of its own, so the session is not filed with those of the folder it was run from.
    with tempfile.TemporaryDirectory() as workdir:
        return check_in(Path(workdir))


def check_in(workdir: Path) -> dict[str, Any]:
    session = str(uuid.uuid4())
    argv = [
        "claude", "-p", "--session-id", session,
        # A streamed input keeps the session open until its standard input closes, so it runs while it is checked.
        "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
    ]  # fmt: skip
    env = {k: v for k, v in os.environ.items() if k not in PARENT_VARIABLES}
    errors = workdir / "stderr.txt"
    # Its errors go to a file, which never fills as an unread pipe would.
    with errors.open("w", encoding="utf-8") as err:
        proc = subprocess.Popen(
            argv, cwd=workdir, env=env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err, text=True
        )
    try:
        active_after = wait_until_active(proc, session, errors)
        try:
            proc.communicate("", timeout=EXIT_LIMIT)  # closes its input with no prompt sent: it exits
        except subprocess.TimeoutExpired as e:
            msg = f"claude did not exit within {EXIT_LIMIT:.0f} seconds of its input closing"
            raise CheckError(ErrorCode.CLAUDE_FAILED, msg, "rerun; if it stays, look at the run's log") from e
        if proc.returncode != 0:
            msg = f"claude exited with {proc.returncode}: {read(errors)}"
            raise CheckError(ErrorCode.CLAUDE_FAILED, msg, "read the error; rerun if it stays")
        if (state := state_of(session)) == SessionState.ACTIVE:
            msg = f"issue.py gives session {session} as active after it exited"
            raise CheckError(ErrorCode.STILL_ACTIVE, msg, FIX_HINT)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    return {"session": session, "active_after": active_after, "after_exit": state}


class GitHub:
    def __init__(self, repo_dir: Path) -> None:
        self.repo_dir = repo_dir

    def _gh(self, *args: str) -> str:
        return issue.run(["gh", *args], self.repo_dir)

    def find_open(self, title: str) -> int | None:
        """The open issue this workflow filed under the title, if any."""
        # The REST list, not gh issue list --label, which searches: an issue opened seconds ago is not indexed
        # yet, and a quick rerun would open a second one.
        query = "state=open&labels=chore&creator=github-actions%5Bbot%5D&per_page=100"
        found = json.loads(self._gh("api", f"repos/{{owner}}/{{repo}}/issues?{query}"))
        # The list holds pull requests too; they carry a pull_request key.
        return next((i["number"] for i in found if i["title"] == title and "pull_request" not in i), None)

    def texts(self, n: int) -> list[str]:
        data = json.loads(self._gh("issue", "view", str(n), "--json", "body,comments"))
        return [data["body"], *(c["body"] for c in data["comments"])]

    def create(self, title: str, body: str) -> int:
        url = self._gh("issue", "create", "--title", title, "--label", "chore", "--body", body)
        return int(url.strip().rsplit("/", 1)[-1])

    def comment(self, n: int, body: str) -> None:
        self._gh("issue", "comment", str(n), "--body", body)


def run_url() -> str | None:
    parts = [os.environ.get(k) for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")]
    if not all(parts):
        return None
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    return f"{parts[0]}/{parts[1]}/actions/runs/{parts[2]}/attempts/{attempt}"


def read_reply(text: str) -> dict[str, Any]:
    try:
        reply = json.loads(text)
    except ValueError as e:
        raise RefusalError(issue.ErrorCode.USAGE, f"the reply on standard input is not JSON: {e}") from e
    if not isinstance(reply, dict):
        reply = {}
    fields = {"ok": bool} | ({} if reply.get("ok") is True else {"error": str, "message": str})
    if not all(isinstance(reply.get(k), t) for k, t in fields.items()):
        raise RefusalError(
            issue.ErrorCode.USAGE,
            f"the reply on standard input is not one of run: it needs {', '.join(fields)}",
            hint="python3 scripts/claude_check.py run > reply.json; then report < reply.json",
        )
    return reply


def report(gh: GitHub, text: str) -> dict[str, Any]:
    reply = read_reply(text)
    if reply["ok"]:
        return {"issue": None, "action": "none"}
    url = run_url()
    version = f"Claude Code {reply['version']}" if reply.get("version") else "a Claude Code that gave no version"
    # The message can quote Claude Code's error; in a code block, no @name in it notifies anyone.
    failed = f"{version}: `{reply['error']}`\n\n```text\n{reply['message']}\n```"
    where = f"\n\nRun: {url}" if url else ""
    if (n := gh.find_open(TITLE)) is None:
        body = (
            "### What and why\n"
            f"The daily check (`.github/workflows/claude-check.yml`, issue #194) failed with {failed}{where}\n\n"
            f"{reply.get('hint', '')}\n\n"
            "Add this issue to the Blueprint project before `uv run scripts/issue.py start` on it: the workflow's"
            " token cannot. Once the cause is fixed, rerun the workflow to confirm it."
        )
        return {"issue": gh.create(TITLE, body), "action": "created"}
    # A rerun of the report for the same run of the workflow adds nothing.
    if url and any(url in t for t in gh.texts(n)):
        return {"issue": n, "action": "none"}
    gh.comment(n, f"Failed again with {failed}{where}")
    return {"issue": n, "action": "commented"}


def refusal(code: str, message: str, hint: str | None) -> dict[str, Any]:
    return {"ok": False, "error": code, "message": message} | ({"hint": hint} if hint else {})


def execute(
    argv: list[str], workdir: Path, read_stdin: Callable[[], str] = sys.stdin.read, gh: GitHub | None = None
) -> dict[str, Any]:
    version = None
    try:
        match argv:
            case ["run"]:
                version = claude_version()
                return {"ok": True, "version": version, **check()}
            case ["report"]:
                return {"ok": True, **report(gh or GitHub(workdir), read_stdin())}
            case _:
                return refusal(ErrorCode.USAGE, "usage: claude_check.py run | report < reply.json", None)
    except (CheckError, RefusalError) as e:  # a RefusalError is issue.py's: unsupported_claude
        envelope = refusal(e.code, e.message, e.hint)
    except CommandFailedError as e:
        envelope = refusal(ErrorCode.COMMAND_FAILED, str(e), None)
    except Exception as e:  # the caller gets an envelope, never a traceback
        envelope = refusal(ErrorCode.INTERNAL, f"{type(e).__name__}: {e}", None)
    # unread: the files are not read as issue.py reads them; otherwise the check did not run to the end.
    return envelope | {"unread": envelope["error"] in UNREAD} | ({"version": version} if version else {})


def main() -> int:
    result = execute(sys.argv[1:], Path.cwd())
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
