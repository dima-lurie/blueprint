import json
import shutil
import subprocess
from pathlib import Path

import pytest

import commits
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


@pytest.mark.parametrize("scope", ["cli", "issue.py", "agent-contracts", "plugin/bin", "e7", ".githooks"])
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


def test_the_comment_lines_of_the_template_after_the_subject_are_not_judged(tmp_path):
    reply = check(tmp_path, "\nchore: tidy\n\n# Please enter the commit message\n")
    assert reply["ok"] is True
    assert reply["type"] == "chore"


def test_a_first_line_with_a_hash_is_the_subject_and_a_later_line_does_not_stand_in_for_it(tmp_path):
    # `git commit -m "#87 ..." -m "fix: ..."` keeps the first line as the subject.
    reply = check(tmp_path, "#87 hack the hook\n\nfix: this is the body\n")
    assert reply["error"] == "not_conventional"
    assert "#87 hack the hook" in reply["message"]


@pytest.mark.parametrize(
    "message",
    [
        "Merge remote-tracking branch 'origin/main' into 87-conventional-commits-rule\n",
        "Merge branch 'main' into 87-conventional-commits-rule\n",
        "Merge branches 'a' and 'b'\n",
        "Merge tag 'v1' into work\n",
        "Merge commit '17f43da' into work\n",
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
        "Merge the two parsers into one\n",
        "Merge pull request #53 from dima-lurie/45-blueprint-command\n",
        'Revert "chore: tidy"\n',
        "fixup! chore: tidy\n",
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


@pytest.mark.parametrize("scope", ["CLI", "", "two words", "cli,store"])
def test_a_bad_scope_is_refused(tmp_path, scope):
    reply = check(tmp_path, f"fix({scope}): refuse an empty name\n")
    assert reply["error"] == "bad_scope"
    assert "lowercase" in reply["hint"]


@pytest.mark.parametrize("message", ["", "\n\n", "# only a comment\n", "\n# Please enter the commit message\n#\n"])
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


def test_a_message_that_is_not_utf8_is_still_judged(tmp_path):
    file = tmp_path / "COMMIT_EDITMSG"
    file.write_bytes(b"fix: caf\xe9\n")
    assert execute(["message", str(file)])["ok"] is True


def test_a_crash_is_reported_as_internal(tmp_path, monkeypatch):
    def crash(line: str) -> None:
        raise ValueError(line)

    monkeypatch.setattr(commits, "parse", crash)
    reply = check(tmp_path, "fix: anything\n")
    assert reply["ok"] is False
    assert reply["error"] == "internal"
    assert reply["hint"]


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, check=False, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repo whose commits pass through this repo's commit-msg hook."""
    (tmp_path / ".githooks").mkdir()
    (tmp_path / "scripts").mkdir()
    for name in (".githooks/commit-msg", ".githooks/isolate.sh", "scripts/commits.py"):
        shutil.copy(REPO / name, tmp_path / name)
    for args in (
        ["init", "-q", "-b", "main"],
        ["config", "user.name", "test"],
        ["config", "user.email", "test@example.com"],
        ["config", "core.hooksPath", ".githooks"],
    ):
        assert git(tmp_path, *args).returncode == 0
    return tmp_path


def subjects(repo: Path) -> list[str]:
    return git(repo, "log", "--format=%s").stdout.splitlines()


def test_git_refuses_a_commit_with_free_text_and_shows_what_to_write(repo):
    result = git(repo, "commit", "--allow-empty", "-m", "Add the checker")
    assert result.returncode == 1
    reply = json.loads(result.stderr)
    assert reply["error"] == "not_conventional"
    assert "<type>(<scope>)!: <subject>" in reply["hint"]
    assert subjects(repo) == []


def test_git_takes_a_conventional_commit_and_the_hook_says_nothing(repo):
    result = git(repo, "commit", "--allow-empty", "-m", "test(commits): cover the hook")
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    assert subjects(repo) == ["test(commits): cover the hook"]


def test_git_takes_a_commit_made_from_a_subfolder(repo):
    (repo / "deep" / "er").mkdir(parents=True)
    result = git(repo / "deep" / "er", "commit", "--allow-empty", "-m", "chore: from below")
    assert result.returncode == 0, result.stderr
    assert git(repo / "deep" / "er", "commit", "--allow-empty", "-m", "From below").returncode == 1


def test_git_takes_the_merge_commit_it_writes(repo):
    assert git(repo, "commit", "--allow-empty", "-m", "chore: start").returncode == 0
    assert git(repo, "switch", "-q", "-c", "side").returncode == 0
    assert git(repo, "commit", "--allow-empty", "-m", "chore: on the side").returncode == 0
    assert git(repo, "switch", "-q", "main").returncode == 0
    result = git(repo, "merge", "--no-ff", "--no-edit", "side")
    assert result.returncode == 0, result.stderr
    assert subjects(repo)[0] == "Merge branch 'side'"
