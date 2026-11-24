import json
import subprocess
from pathlib import Path

import pytest

from commits import Type, execute

REPO = Path(__file__).parents[2]


def check(tmp_path: Path, message: str) -> dict:
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text(message, encoding="utf-8")
    return execute(["message", str(file)])


@pytest.mark.parametrize("commit_type", list(Type))
def test_each_type_is_accepted(tmp_path, commit_type):
    reply = check(tmp_path, f"{commit_type}: say what changed\n")
    assert reply == {
        "ok": True,
        "merge": False,
        "type": commit_type,
        "scope": None,
        "breaking": False,
        "subject": "say what changed",
    }


def test_there_are_seven_types():
    assert [str(t) for t in Type] == ["feat", "fix", "refactor", "docs", "test", "ci", "chore"]


@pytest.mark.parametrize("scope", ["cli", "issue.py", "agent-contracts", "plugin/bin", "e7"])
def test_a_scope_is_reported(tmp_path, scope):
    reply = check(tmp_path, f"fix({scope}): refuse an empty name\n")
    assert reply["ok"] is True
    assert reply["scope"] == scope


@pytest.mark.parametrize(
    ("message", "scope"),
    [("feat!: drop the old reply field\n", None), ("feat(cli)!: drop the old reply field\n", "cli")],
)
def test_a_breaking_change_is_reported(tmp_path, message, scope):
    reply = check(tmp_path, message)
    assert reply["ok"] is True
    assert reply["breaking"] is True
    assert reply["scope"] == scope


def test_only_the_subject_is_judged(tmp_path):
    reply = check(tmp_path, "docs: say how a release is made\n\nAny text: here, in any form.\n")
    assert reply["ok"] is True
    assert reply["subject"] == "say how a release is made"


def test_the_comment_lines_of_the_template_are_skipped(tmp_path):
    reply = check(tmp_path, "\n# Please enter the commit message\nchore: tidy\n")
    assert reply["ok"] is True
    assert reply["type"] == "chore"


@pytest.mark.parametrize(
    "message",
    [
        "Merge remote-tracking branch 'origin/main' into 87-conventional-commits-rule\n",
        "Merge branch 'main' into 87-conventional-commits-rule\n",
    ],
)
def test_a_merge_commit_is_exempt(tmp_path, message):
    assert check(tmp_path, message) == {
        "ok": True,
        "merge": True,
        "type": None,
        "scope": None,
        "breaking": False,
        "subject": None,
    }


@pytest.mark.parametrize(
    "message",
    [
        "issue.py finish: a branch GitHub already deleted counts as removed\n",
        "Add the checker\n",
        "fix:no space after the colon\n",
        "fix : a space before the colon\n",
        "fix:\n",
        "fix: \n",
        "(cli): no type\n",
        "fix(cli) : a space after the scope\n",
        "fix!(cli): the mark before the scope\n",
    ],
)
def test_free_text_is_refused_with_the_form(tmp_path, message):
    reply = check(tmp_path, message)
    assert reply["ok"] is False
    assert reply["error"] == "not_conventional"
    assert "<type>(<scope>)!: <subject>" in reply["hint"]
    assert "feat, fix, refactor, docs, test, ci, chore" in reply["hint"]


@pytest.mark.parametrize("message", ["feature: add a command\n", "Fix: a capital\n", "perf: faster\n"])
def test_an_unknown_type_is_refused_with_the_list(tmp_path, message):
    reply = check(tmp_path, message)
    assert reply["error"] == "unknown_type"
    assert "feat, fix, refactor, docs, test, ci, chore" in reply["hint"]


@pytest.mark.parametrize("scope", ["CLI", "", "two words", "-cli"])
def test_a_bad_scope_is_refused(tmp_path, scope):
    reply = check(tmp_path, f"fix({scope}): refuse an empty name\n")
    assert reply["error"] == "bad_scope"
    assert reply["hint"]


@pytest.mark.parametrize("message", ["", "\n\n", "# only a comment\n"])
def test_an_empty_message_is_refused(tmp_path, message):
    reply = check(tmp_path, message)
    assert reply["error"] == "no_message"
    assert reply["hint"]


def test_a_missing_file_is_refused(tmp_path):
    reply = execute(["message", str(tmp_path / "absent")])
    assert reply["error"] == "no_file"
    assert reply["hint"]


@pytest.mark.parametrize("argv", [[], ["message"], ["message", "a", "b"], ["check", "a"], ["--message", "a"]])
def test_other_arguments_are_refused(argv):
    reply = execute(argv)
    assert reply["error"] == "usage"
    assert "commits.py message <file>" in reply["hint"]


def test_a_crash_is_reported_as_internal(tmp_path):
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_bytes(b"\xff\xfe not utf-8")
    reply = execute(["message", str(file)])
    assert reply["ok"] is False
    assert reply["error"] == "internal"
    assert reply["hint"]


def hook(file: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [REPO / ".githooks" / "commit-msg", str(file)], cwd=cwd, check=False, capture_output=True, text=True
    )


def test_the_hook_refuses_free_text_and_says_what_to_write(tmp_path):
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text("Add the checker\n", encoding="utf-8")
    result = hook(file, REPO)
    assert result.returncode == 1
    reply = json.loads(result.stderr)
    assert reply["error"] == "not_conventional"
    assert "<type>(<scope>)!: <subject>" in reply["hint"]


def test_the_hook_is_quiet_when_the_message_passes(tmp_path):
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_text("test(commits): cover the hook\n", encoding="utf-8")
    result = hook(file, REPO)
    assert result.returncode == 0, result.stderr
    assert not result.stdout


def test_the_hook_reads_the_relative_path_git_gives_it():
    result = subprocess.run(
        [REPO / ".githooks" / "commit-msg", "tests/scripts/__init__.py"],
        cwd=REPO,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert json.loads(result.stderr)["error"] == "no_message"
