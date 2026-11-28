import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import commits
from commits import HOOK, Commit, CommandFailedError, GitHub, Type, execute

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


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["message"],
        ["message", "a", "b"],
        ["check", "a"],
        ["--message", "a"],
        ["pr"],
        ["pr", "1", "2"],
        ["pr", "0"],
        ["pr", "-1"],
        ["pr", "#1"],
        ["pr", "x"],
        ["pr", "--number", "1"],
    ],
)
def test_other_arguments_are_refused(argv):
    reply = execute(argv)
    assert reply["error"] == "usage"
    assert "commits.py message <file>" in reply["hint"]
    assert "commits.py pr <number>" in reply["hint"]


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


# pr: the check .github/workflows/commit-format.yml runs


@dataclass
class FakeGitHub(GitHub):
    """PR 1 as commits.py sees it on GitHub: the branch `work` of a local repo, opened against `main`."""

    repo: Path
    pr_title: str = "chore: tidy"
    looked_up: list[str] = field(default_factory=list)

    def title(self, n: int) -> str:
        assert n == 1
        return self.pr_title

    def commits(self, n: int) -> list[Commit]:
        shas = git(self.repo, "rev-list", "--reverse", "main..work").stdout.split()
        return [
            Commit(
                sha,
                git(self.repo, "show", "-s", "--format=%B", sha).stdout,
                len(git(self.repo, "rev-list", "--parents", "-n", "1", sha).stdout.split()) - 1,
            )
            for sha in shas
        ]

    def files(self, n: int) -> list[str]:
        return git(self.repo, "diff", "--name-only", "--no-renames", "main...work").stdout.splitlines()

    def has_hook(self, sha: str) -> bool:
        self.looked_up.append(sha)
        return git(self.repo, "cat-file", "-e", f"{sha}:{HOOK}").returncode == 0


class World:
    def __init__(self, root: Path) -> None:
        self.repo = root
        self.gh = FakeGitHub(root)
        for args in (["init", "-q", "-b", "main"], ["config", "user.name", "test"], ["config", "user.email", "t@x"]):
            assert git(root, *args).returncode == 0

    def commit(self, message: str, *files: str) -> str:
        for name in files or ("work.txt",):
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{path.read_text() if path.exists() else ''}more\n")
            assert git(self.repo, "add", name).returncode == 0
        assert git(self.repo, "commit", "-q", "--allow-empty-message", "-m", message).returncode == 0
        return git(self.repo, "rev-parse", "HEAD").stdout.strip()

    def switch(self, branch: str, *, new: bool = False) -> None:
        assert git(self.repo, "switch", "-q", *(["-c"] if new else []), branch).returncode == 0

    def merge_main(self, message: str) -> str:
        assert git(self.repo, "merge", "-q", "--no-ff", "-m", message, "main").returncode == 0
        return git(self.repo, "rev-parse", "HEAD").stdout.strip()

    def check(self, title: str | None = None) -> dict:
        if title is not None:
            self.gh.pr_title = title
        return execute(["pr", "1"], self.gh)


@pytest.fixture
def world(tmp_path: Path) -> World:
    """main has the rule (the hook is in its tree); `work` branches off it."""
    w = World(tmp_path)
    w.commit("chore: start", "README")
    w.commit("chore: the rule", HOOK)
    w.switch("work", new=True)
    return w


@pytest.fixture
def old_world(tmp_path: Path) -> World:
    """`work` branched off main before main had the rule, as the branch of issue 47 did."""
    w = World(tmp_path)
    w.commit("Start", "README")
    w.switch("work", new=True)
    return w


def test_a_pr_whose_title_and_commits_are_conventional_passes(world):
    world.commit("chore: one")
    world.commit("test(commits): two")

    assert world.check("chore(commits.py): the pr mode") == {
        "ok": True,
        "pr": 1,
        "title": {"merge": False, "type": "chore", "scope": "commits.py", "breaking": False, "subject": "the pr mode"},
        "commits": {"judged": 2, "merges": [], "before_rule": []},
    }
    assert world.gh.looked_up == []  # a commit that passes needs no look at its tree


def test_a_free_text_title_fails_and_passes_once_the_title_is_edited_with_no_push(world):
    head = world.commit("chore: one")

    reply = world.check("Add the pr mode")
    assert reply["ok"] is False
    assert reply["error"] == "not_conventional"
    assert "The PR title" in reply["message"]
    assert "gh pr edit 1 --title" in reply["hint"]
    assert "no push" in reply["hint"]

    assert world.check("chore: add the pr mode")["ok"] is True
    assert git(world.repo, "rev-parse", "HEAD").stdout.strip() == head


@pytest.mark.parametrize(
    ("title", "error"),
    [
        ("Add the pr mode", "not_conventional"),
        ("feature: the pr mode", "unknown_type"),
        ("chore(Commits): the pr mode", "bad_scope"),
    ],
)
def test_a_bad_title_is_refused_with_the_code_of_what_is_wrong(world, title, error):
    world.commit("chore: one")

    reply = world.check(title)

    assert reply["error"] == error
    assert [p["error"] for p in reply["problems"]] == [error]
    assert "gh pr edit 1 --title" in reply["hint"]


def test_a_title_that_reads_like_a_merge_is_not_exempt(world):
    world.commit("chore: one")

    reply = world.check("Merge branch 'main' into work")

    assert reply["error"] == "not_conventional"
    assert "never exempt as a merge" in reply["message"]
    assert "<type>(<scope>)!: <subject>" in reply["hint"]


@pytest.mark.parametrize(
    ("message", "error"),
    [
        ("Add the checker", "not_conventional"),
        ("perf: faster", "unknown_type"),
        ("", "no_message"),
        ("Merge branch of anything, with one parent", "not_conventional"),
    ],
)
def test_a_commit_made_under_the_rule_is_judged(world, message, error):
    world.commit("chore: one")
    sha = world.commit(message)

    reply = world.check()

    assert reply["error"] == error
    assert sha[:7] in reply["message"]
    assert "force-push" in reply["hint"]
    assert world.gh.looked_up == [sha]


def test_a_free_text_commit_from_before_the_rule_is_skipped_and_reported(old_world):
    old = old_world.commit("Design log: decision 66")

    reply = old_world.check()

    assert reply["ok"] is True
    assert reply["commits"] == {"judged": 0, "merges": [], "before_rule": [old]}


def test_once_main_brings_the_rule_in_the_next_commits_are_judged(old_world):
    old = old_world.commit("Design log: decision 66")
    old_world.switch("main")
    old_world.commit("chore: the rule", HOOK)
    old_world.switch("work")
    merge = old_world.merge_main("Bring in main")  # any message: a commit with two parents is a merge
    good = old_world.commit("docs: decision 67")

    assert old_world.check()["commits"] == {"judged": 1, "merges": [merge], "before_rule": [old]}

    bad = old_world.commit("Design log: decision 68")
    reply = old_world.check()
    assert reply["error"] == "not_conventional"
    assert bad[:7] in reply["message"]
    assert good != bad


@pytest.mark.parametrize("title", ["feat: a command", "fix: a crash", "feat(cli)!: a new reply", "fix(unit): x"])
def test_a_feat_or_fix_pr_that_changes_nothing_under_plugin_fails(world, title):
    world.commit("chore: one", "scripts/x.py", "plugins.md", "docs/plugin/x.md")

    reply = world.check(title)

    assert reply["error"] == "no_plugin_change"
    assert "plugin/" in reply["message"]
    assert "chore" in reply["hint"]
    assert "gh pr edit 1 --title" in reply["hint"]


@pytest.mark.parametrize("title", ["feat: a command", "fix: a crash"])
def test_a_feat_or_fix_pr_that_changes_plugin_passes(world, title):
    world.commit("feat: one", "plugin/cli/x.py")

    assert world.check(title)["ok"] is True


def test_deleting_a_file_under_plugin_changes_plugin(world):
    world.switch("main")
    world.commit("chore: a file", "plugin/old.py")
    world.switch("work")
    assert git(world.repo, "merge", "-q", "main").returncode == 0
    assert git(world.repo, "rm", "-q", "plugin/old.py").returncode == 0
    assert git(world.repo, "commit", "-q", "-m", "fix: drop the old file").returncode == 0

    assert world.check("fix: drop the old file")["ok"] is True


def test_every_problem_is_listed_and_the_first_is_the_reply(world):
    sha = world.commit("Add the checker")

    reply = world.check("feature: the pr mode")

    assert reply["error"] == "unknown_type"
    assert [p["error"] for p in reply["problems"]] == ["unknown_type", "not_conventional"]
    assert sha[:7] in reply["problems"][1]["message"]
    assert all(set(p) == {"error", "message", "hint"} for p in reply["problems"])


def test_a_failed_read_of_github_is_command_failed(world):
    class Down(FakeGitHub):
        def title(self, n: int) -> str:
            raise CommandFailedError(["gh", "api", "repos/o/r/pulls/1"], "HTTP 502\n")

    reply = execute(["pr", "1"], Down(world.repo))

    assert reply["ok"] is False
    assert reply["error"] == "command_failed"
    assert "HTTP 502" in reply["message"]
    assert reply["hint"]
