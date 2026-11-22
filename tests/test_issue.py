import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import issue
from issue import PR, CommandFailedError, GitHub, RefusalError, branch_pr, execute


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@dataclass
class FakePR:
    number: int
    branch: str
    state: str
    head: str
    closes: int


@dataclass
class FakeGitHub(GitHub):
    """GitHub as issue.py sees it, backed by a local bare repo standing in for origin."""

    origin: Path
    issues: dict[int, tuple[str, str]] = field(default_factory=dict)
    prs: list[FakePR] = field(default_factory=list)
    status: dict[int, str] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)

    def issue_state(self, n: int) -> tuple[str, str]:
        return self.issues[n]

    def open_prs_linked(self, n: int) -> list[int]:
        return [p.number for p in self.prs if p.state == "OPEN" and p.closes == n]

    def prs_of_branch(self, branch: str) -> list[PR]:
        return [PR(p.number, p.state, p.head) for p in self.prs if p.branch == branch]

    def develop(self, n: int, branch: str) -> None:
        self.calls.append(f"develop {n} {branch}")
        git(self.origin, "branch", branch, "main")

    def close(self, n: int, reason: str) -> None:
        self.calls.append(f"close {n} {reason}")
        if self.issues[n][0] == "OPEN":  # gh leaves a closed issue as it is
            self.issues[n] = ("CLOSED", reason.upper().replace(" ", "_"))

    def reopen(self, n: int) -> None:
        self.calls.append(f"reopen {n}")
        self.issues[n] = ("OPEN", "REOPENED")

    def set_status(self, n: int, status: str) -> None:
        self.status[n] = status


@dataclass
class World:
    main: Path
    origin: Path
    hub: Path  # where GitHub merges PRs
    gh: FakeGitHub

    def run(self, *argv: str) -> dict:
        return execute(list(argv), self.main, self.gh)

    def worktree(self, branch: str) -> Path:
        return self.main.parent / "blueprint-worktrees" / f"blueprint-{branch}"

    def push_commit(self, branch: str) -> str:
        wt = self.worktree(branch)
        (wt / "work.txt").write_text(f"{(wt / 'work.txt').exists()} more\n")
        git(wt, "add", "work.txt")
        git(wt, "commit", "-q", "-m", "work")
        git(wt, "push", "-q", "origin", branch)
        return git(wt, "rev-parse", "HEAD")

    def open_pr(self, branch: str) -> FakePR:
        head = self.push_commit(branch)
        pr = FakePR(100 + len(self.gh.prs), branch, "OPEN", head, int(branch.split("-", maxsplit=1)[0]))
        self.gh.prs.append(pr)
        return pr

    def merge(self, pr: FakePR, how: str = "merge") -> None:
        """As GitHub does: main gains the PR, the head branch is deleted, the issue closes."""
        git(self.hub, "fetch", "-q", "origin")
        git(self.hub, "checkout", "-q", "-B", "main", "origin/main")
        if how == "squash":
            git(self.hub, "merge", "-q", "--squash", pr.head)
            git(self.hub, "commit", "-q", "-m", f"squash #{pr.number}")
        else:
            mode = {"merge": "--no-ff", "fast-forward": "--ff-only"}[how]
            git(self.hub, "merge", "-q", mode, "-m", f"merge #{pr.number}", pr.head)
        git(self.hub, "push", "-q", "origin", "main")
        git(self.origin, "branch", "-D", pr.branch)
        pr.state = "MERGED"
        self.gh.issues[pr.closes] = ("CLOSED", "COMPLETED")

    def branches(self) -> tuple[list[str], list[str]]:
        git(self.main, "fetch", "-q", "--prune", "origin")
        local = git(self.main, "for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads")
        remote = git(self.origin, "for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads")
        return local.split(), remote.split()


# Every test in this file is kept off the real git config.
pytestmark = pytest.mark.usefixtures("isolated_git")


def clear_git_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    # Run from a git hook, pytest inherits GIT_DIR and friends, and the test repos' git commands
    # would then act on the real repo.
    for name in [n for n in os.environ if n.startswith("GIT_")]:
        monkeypatch.delenv(name)


@pytest.fixture
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clear_git_variables(monkeypatch)
    (tmp_path / "gitconfig").write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.com")


def test_git_variables_from_the_caller_are_cleared(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CONFIG_KEY_0"):
        monkeypatch.setenv(name, "/the/real/repo")
    clear_git_variables(monkeypatch)
    assert not [n for n in os.environ if n.startswith("GIT_")]


@pytest.fixture
def world(tmp_path: Path) -> World:
    origin = tmp_path / "origin.git"
    main = tmp_path / "blueprint"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(main))
    (main / "README").write_text("blueprint\n")
    git(main, "add", "README")
    git(main, "commit", "-q", "-m", "init")
    git(main, "push", "-q", "origin", "main")
    git(tmp_path, "clone", "-q", str(origin), str(tmp_path / "hub"))
    gh = FakeGitHub(origin=origin, issues={7: ("OPEN", ""), 8: ("OPEN", "")})
    return World(main, origin, tmp_path / "hub", gh)


def started(world: World, slug: str = "work") -> str:
    assert world.run("start", "7", slug)["ok"]
    return f"7-{slug}"


# start


def test_start_creates_linked_branch_and_worktree(world: World) -> None:
    result = world.run("start", "7", "work")

    assert result == {
        "ok": True,
        "issue": 7,
        "branch": "7-work",
        "worktree": str(world.worktree("7-work")),
        "status": "In Progress",
    }
    assert git(world.worktree("7-work"), "branch", "--show-current") == "7-work"
    assert world.branches() == (["7-work", "main"], ["7-work", "main"])
    assert world.gh.status == {7: "In Progress"}


def test_start_points_git_at_the_committed_hooks(world: World) -> None:
    world.run("start", "7", "work")

    assert git(world.worktree("7-work"), "config", "core.hooksPath") == ".githooks"


def test_start_refuses_closed_issue(world: World) -> None:
    world.gh.issues[7] = ("CLOSED", "COMPLETED")

    assert world.run("start", "7", "work")["error"] == "issue_not_open"
    assert world.gh.calls == []


def test_start_refuses_while_issue_has_open_pr(world: World) -> None:
    world.open_pr(started(world))

    result = world.run("start", "7", "other")

    assert result["error"] == "open_pr"
    assert "#100" in result["message"]
    assert world.branches() == (["7-work", "main"], ["7-work", "main"])


def test_start_refuses_branch_without_pr(world: World) -> None:
    started(world)

    assert world.run("start", "7", "other")["error"] == "branch_without_pr"
    assert world.branches() == (["7-work", "main"], ["7-work", "main"])


def test_start_removes_closed_pr_branch_and_reuses_its_slug(world: World) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"

    result = world.run("start", "7", "work")

    assert result["ok"], result
    assert result["removed"] == [
        {
            "branch": "7-work",
            "worktree": str(world.worktree("7-work")),
            "local": "deleted",
            "remote": "deleted",
        }
    ]
    assert git(world.worktree("7-work"), "rev-parse", "HEAD") == git(world.main, "rev-parse", "HEAD")


def test_start_refuses_branch_moved_since_its_pr_closed(world: World) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"
    world.push_commit("7-work")

    result = world.run("start", "7", "work")

    assert result["error"] == "branch_moved"
    assert "commits since PR #100" in result["message"]
    assert "removed" not in result
    assert world.worktree("7-work").exists()


def test_a_reused_branch_name_is_not_taken_for_its_old_pr(world: World) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"
    assert world.run("start", "7", "work")["ok"]  # 7-work again, fresh from main

    assert world.run("start", "7", "other")["error"] == "branch_without_pr"
    assert world.run("finish", "7", "--not-planned")["error"] == "branch_without_pr"
    world.open_pr("7-work")
    assert world.run("finish", "7", "--not-planned")["error"] == "open_pr"


@pytest.mark.parametrize("how", ["merge", "squash"])
def test_a_branch_cut_after_a_merge_is_not_taken_for_the_merged_pr(world: World, how: str) -> None:
    world.merge(world.open_pr(started(world)), how)
    world.gh.issues[7] = ("OPEN", "REOPENED")
    assert world.run("start", "7", "work")["ok"]  # 7-work again, from the new main

    assert world.run("start", "7", "other")["error"] == "branch_without_pr"
    world.push_commit("7-work")
    assert world.run("finish", "7", "--not-planned")["error"] == "branch_without_pr"


def test_commits_after_a_merge_keep_the_branch(world: World) -> None:
    world.merge(world.open_pr(started(world)))
    wt = world.worktree("7-work")
    (wt / "more.txt").write_text("after the merge\n")
    git(wt, "add", "more.txt")
    git(wt, "commit", "-q", "-m", "more")

    result = world.run("finish", "7")

    assert result["error"] == "branch_moved"
    assert wt.exists()


def test_finish_refuses_locked_worktree_before_deleting(world: World) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"
    git(world.main, "worktree", "lock", str(world.worktree("7-work")))

    result = world.run("finish", "7", "--not-planned")

    assert result["error"] == "locked_worktree"
    assert "removed" not in result
    assert world.branches() == (["7-work", "main"], ["7-work", "main"])


def test_finish_refuses_a_worktree_deleted_by_hand(world: World) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"
    shutil.rmtree(world.worktree("7-work"))

    result = world.run("finish", "7", "--not-planned")

    assert result["error"] == "missing_worktree"
    assert world.branches() == (["7-work", "main"], ["7-work", "main"])


def test_finish_refuses_a_branch_checked_out_in_the_main_checkout(world: World) -> None:
    first = world.open_pr(started(world, "a"))
    first.state = "CLOSED"
    git(world.main, "switch", "-q", "-c", "7-b")  # sorts after 7-a
    git(world.main, "push", "-q", "origin", "7-b")
    head = git(world.main, "rev-parse", "HEAD")
    world.gh.prs.append(FakePR(200, "7-b", "CLOSED", head, 7))

    result = world.run("finish", "7", "--not-planned")

    assert result["error"] == "checked_out_in_main"
    assert world.branches() == (["7-a", "7-b", "main"], ["7-a", "7-b", "main"])


def test_start_refuses_dirty_worktree_of_closed_pr_before_deleting(
    world: World,
) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"
    (world.worktree("7-work") / "scratch").write_text("unsaved")

    assert world.run("start", "7", "work")["error"] == "dirty_worktree"
    assert world.branches() == (["7-work", "main"], ["7-work", "main"])


def test_start_refuses_existing_path(world: World) -> None:
    world.worktree("7-work").mkdir(parents=True)

    assert world.run("start", "7", "work")["error"] == "path_exists"
    assert world.gh.calls == []


def test_start_ignores_branches_of_other_issues(world: World) -> None:
    started(world)

    assert world.run("start", "8", "work")["ok"]


# finish


@pytest.mark.parametrize("how", ["merge", "squash", "fast-forward"])
def test_finish_after_merge_removes_everything_and_fast_forwards_main(world: World, how: str) -> None:
    pr = world.open_pr(started(world))
    world.merge(pr, how)

    result = world.run("finish", "7")

    assert result["ok"], result
    assert (result["state"], result["state_reason"]) == ("CLOSED", "COMPLETED")
    assert result["removed"] == [
        {
            "branch": "7-work",
            "worktree": str(world.worktree("7-work")),
            "local": "deleted",
        }
    ]
    assert not world.worktree("7-work").exists()
    assert world.branches() == (["main"], ["main"])
    assert git(world.main, "rev-parse", "main") == git(world.origin, "rev-parse", "main")
    assert world.gh.calls == ["develop 7 7-work"]


def test_finish_not_planned_rewrites_the_completed_close_of_a_merge(
    world: World,
) -> None:
    world.merge(world.open_pr(started(world)))

    result = world.run("finish", "7", "--not-planned")

    assert (result["state"], result["state_reason"]) == ("CLOSED", "NOT_PLANNED")
    assert world.gh.calls[1:] == ["reopen 7", "close 7 not planned"]


def test_finish_keeps_a_close_reason_set_by_hand(world: World) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"
    world.gh.issues[7] = ("CLOSED", "DUPLICATE")

    result = world.run("finish", "7", "--not-planned")

    assert (result["state"], result["state_reason"]) == ("CLOSED", "DUPLICATE")
    assert world.gh.calls == ["develop 7 7-work"]


def test_finish_refuses_completed_close_without_merge_before_deleting(
    world: World,
) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"

    result = world.run("finish", "7")

    assert result["error"] == "no_merged_pr"
    assert world.worktree("7-work").exists()
    assert world.branches() == (["7-work", "main"], ["7-work", "main"])


def test_finish_not_planned_closes_an_open_issue_and_its_closed_pr_branches(
    world: World,
) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"

    result = world.run("finish", "7", "--not-planned")

    assert (result["state"], result["state_reason"]) == ("CLOSED", "NOT_PLANNED")
    assert world.branches() == (["main"], ["main"])


def test_finish_refuses_open_pr(world: World) -> None:
    world.open_pr(started(world))

    assert world.run("finish", "7")["error"] == "open_pr"
    assert world.worktree("7-work").exists()


def test_finish_refuses_branch_without_pr(world: World) -> None:
    started(world)

    assert world.run("finish", "7", "--not-planned")["error"] == "branch_without_pr"
    assert world.gh.issues[7] == ("OPEN", "")


def test_finish_checks_every_branch_before_deleting_any(world: World) -> None:
    first = world.open_pr(started(world, "a"))
    first.state = "CLOSED"
    git(world.main, "branch", "7-b")  # sorts after 7-a, has no PR
    git(world.main, "push", "-q", "origin", "7-b")

    assert world.run("finish", "7", "--not-planned")["error"] == "branch_without_pr"
    assert world.branches() == (["7-a", "7-b", "main"], ["7-a", "7-b", "main"])


def test_finish_with_main_not_checked_out_leaves_it(world: World) -> None:
    pr = world.open_pr(started(world))
    world.merge(pr)
    git(world.main, "switch", "-q", "-c", "elsewhere")

    result = world.run("finish", "7")

    assert result["ok"], result
    assert git(world.main, "rev-parse", "main") != pr.head


# interface


@pytest.mark.parametrize(
    ("argv", "field"),
    [
        ([], None),
        (["start", "7"], None),
        (["start", "x", "work"], "n"),
        (["start", "7", "Work"], "slug"),
        (["finish", "7", "--nope"], None),
    ],
)
def test_usage_errors(world: World, argv: list[str], field: str | None) -> None:
    result = world.run(*argv)

    assert result["error"] == "usage"
    assert result.get("field") == field


def test_failed_command_is_an_envelope_with_what_was_done(world: World) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"

    def fail(n: int, branch: str) -> None:
        raise CommandFailedError(["gh", "issue", "develop"], "HTTP 502")

    world.gh.develop = fail  # type: ignore[method-assign]
    result = world.run("start", "7", "work")

    assert result["error"] == "command_failed"
    assert "HTTP 502" in result["message"]
    assert result["removed"] == [
        {
            "branch": "7-work",
            "worktree": str(world.worktree("7-work")),
            "local": "deleted",
            "remote": "deleted",
        }
    ]


@pytest.mark.parametrize(
    ("failing", "removed"),
    [
        (("worktree", "remove"), None),
        (("branch", "-q", "-D"), {"worktree"}),
        (("push", "-q", "origin", "--delete"), {"worktree", "local"}),
    ],
)
def test_a_failed_removal_reports_only_what_was_deleted(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    failing: tuple[str, ...],
    removed: set[str] | None,
) -> None:
    pr = world.open_pr(started(world))
    pr.state = "CLOSED"
    real_git = issue.Repo.git

    def git_failing(self: issue.Repo, *args: str) -> str:
        if args[: len(failing)] == failing:
            raise CommandFailedError(["git", *args], "failed")
        return real_git(self, *args)

    monkeypatch.setattr(issue.Repo, "git", git_failing)
    result = world.run("finish", "7", "--not-planned")

    assert result["error"] == "command_failed"
    if removed is None:
        assert "removed" not in result
    else:
        assert len(result["removed"]) == 1
        assert set(result["removed"][0]) - {"branch"} == removed


def test_unexpected_exception_is_an_envelope(world: World) -> None:
    del world.gh.issues[7]

    result = world.run("start", "7", "work")

    assert result["error"] == "internal"
    assert result["message"].startswith("KeyError")


def test_branch_pr_prefers_open_then_latest() -> None:
    closed, merged, opened = (
        PR(1, "CLOSED", "a"),
        PR(3, "MERGED", "c"),
        PR(2, "OPEN", "b"),
    )
    assert branch_pr([]) is None
    assert branch_pr([closed, merged, opened]) == opened
    assert branch_pr([closed, merged]) == merged


# the real GitHub class, against gh output in the shape recorded from the live repo


def recorded_gh(monkeypatch: pytest.MonkeyPatch, outputs: dict[str, str]) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake_run(argv: list[str], cwd: Path) -> str:
        calls.append(argv)
        return outputs.get(" ".join(argv[1:3]), "")

    monkeypatch.setattr(issue, "run", fake_run)
    return calls


def ref(n: int) -> str:
    return f'{{"id": "I_{n}", "number": {n}, "repository": {{"name": "blueprint"}}, "url": "u"}}'


def test_github_reads_issue_and_pr_state(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded_gh(
        monkeypatch,
        {
            "issue view": '{"state": "OPEN", "stateReason": ""}',
            "pr list": f"""[
              {{"number": 27, "closingIssuesReferences": [{ref(10)}]}},
              {{"number": 26, "closingIssuesReferences": [{ref(24)}, {ref(10)}]}},
              {{"number": 25, "closingIssuesReferences": []}}
            ]""",
        },
    )
    gh = GitHub(Path())

    assert gh.issue_state(10) == ("OPEN", "")
    assert gh.open_prs_linked(10) == [27, 26]
    assert gh.open_prs_linked(24) == [26]


def test_github_reads_prs_of_a_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    recorded_gh(
        monkeypatch,
        {"pr list": '[{"headRefOid": "f39d0b8", "number": 12, "state": "MERGED"}]'},
    )

    assert GitHub(Path()).prs_of_branch("5-x") == [PR(12, "MERGED", "f39d0b8")]


PROJECT_OUTPUTS = {
    "project field-list": """{"fields": [
        {"id": "F_title", "name": "Title", "type": "ProjectV2Field"},
        {"id": "F_status", "name": "Status", "type": "ProjectV2SingleSelectField",
         "options": [{"id": "o_todo", "name": "Todo"}, {"id": "o_prog", "name": "In Progress"}]}
    ], "totalCount": 2}""",
    "project view": '{"id": "P_1", "number": 3, "title": "Blueprint"}',
    "project item-list": """{"items": [
        {"id": "I_draft", "content": {"type": "DraftIssue", "title": "x"}},
        {"id": "I_2", "content": {"type": "Issue", "number": 2, "title": "y"}},
        {"id": "I_10", "content": {"type": "Issue", "number": 10, "title": "z"}}
    ], "totalCount": 3}""",
}


def test_github_set_status_edits_the_issue_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = recorded_gh(monkeypatch, PROJECT_OUTPUTS)

    GitHub(Path()).set_status(10, "In Progress")

    assert calls[-1] == [
        "gh", "project", "item-edit", "--project-id", "P_1", "--id", "I_10",
        "--field-id", "F_status", "--single-select-option-id", "o_prog",
    ]  # fmt: skip


def test_github_set_status_refuses_an_issue_not_on_the_project(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded_gh(monkeypatch, PROJECT_OUTPUTS)

    with pytest.raises(RefusalError) as e:
        GitHub(Path()).set_status(99, "In Progress")
    assert e.value.code == "not_on_project"


def test_github_set_status_names_a_missing_option(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded_gh(monkeypatch, PROJECT_OUTPUTS)

    with pytest.raises(RuntimeError, match="no Status option 'Blocked'"):
        GitHub(Path()).set_status(10, "Blocked")
