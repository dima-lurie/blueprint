import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import dev
from dev import COMMANDS, execute
from tests.scripts.support import git

REPO = Path(__file__).parents[2]
SYSTEM_PATH = "/usr/bin:/bin"

# Every test in this file is kept off the real git config and Claude Code folder.
pytestmark = pytest.mark.usefixtures("isolated_git", "isolated_claude")


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    return folder


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    main = tmp_path / "blueprint"
    main.mkdir()
    git(main, "init", "-q", "-b", "main")
    return main


def recorder(monkeypatch: pytest.MonkeyPatch, module: Any) -> list[list[str]]:
    calls: list[list[str]] = []

    def execute(argv: list[str], cwd: Path) -> dict[str, Any]:
        calls.append(argv)
        return {"ok": True, "ran": argv}

    monkeypatch.setattr(module, "execute", execute)
    return calls


# the commands


def test_no_arguments_lists_every_command() -> None:
    result = execute([], Path())

    assert result["ok"] is True
    assert "dev issue start <n> <slug>" in result["commands"]
    assert "dev env setup" in result["commands"]
    assert len(result["commands"]) == sum(len(v) for v in COMMANDS.values())


@pytest.mark.parametrize(
    ("argv", "sent"),
    [
        (["issue", "start", "7", "work"], ["start", "7", "work"]),
        (["issue", "next"], ["next"]),
        (["issue", "finish", "7", "--not-planned"], ["finish", "7", "--not-planned"]),
    ],
)
def test_an_issue_command_goes_to_issue_py(monkeypatch: pytest.MonkeyPatch, argv: list[str], sent: list[str]) -> None:
    calls = recorder(monkeypatch, dev.issue)

    assert execute(argv, Path()) == {"ok": True, "ran": sent}
    assert calls == [sent]


@pytest.mark.parametrize(
    ("argv", "sent"),
    [
        (["release", "prepare"], []),
        (["release", "prepare", "--level", "minor"], ["--level", "minor"]),
        (["release", "publish", "a" * 40, "--before", "b" * 40], ["publish", "a" * 40, "--before", "b" * 40]),
    ],
)
def test_a_release_command_goes_to_release_py(
    monkeypatch: pytest.MonkeyPatch, argv: list[str], sent: list[str]
) -> None:
    calls = recorder(monkeypatch, dev.release)

    assert execute(argv, Path())["ok"] is True
    assert calls == [sent]


@pytest.mark.parametrize(
    "argv",
    [
        ["nope"],
        ["nope", "start"],
        ["issue"],
        ["issue", "begin", "7"],
        ["env", "setup", "--force"],
        ["release", "prepare", "publish", "a" * 40],
    ],
)
def test_other_arguments_are_refused_with_the_list(monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> None:
    calls = recorder(monkeypatch, dev.release)

    result = execute(argv, Path())

    assert result["ok"] is False
    assert result["error"] == "usage"
    assert result["hint"]
    assert result["commands"] == execute([], Path())["commands"]
    assert calls == []


def test_the_scripts_refusal_comes_back_as_it_is(tmp_path: Path) -> None:
    result = execute(["issue", "start", "x", "work"], tmp_path)

    assert result["ok"] is False
    assert result["error"] == "command_failed"  # not a git repo


# env setup


def test_setup_links_dev_and_points_git_at_the_hooks(home: Path, clone: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", f"{home / '.local' / 'bin'}{os.pathsep}{os.environ['PATH']}")
    (clone / "sub").mkdir()

    result = execute(["env", "setup"], clone / "sub")

    link = home / ".local" / "bin" / "dev"
    assert result == {
        "ok": True,
        "link": str(link),
        "linked": True,
        "target": str(clone / "dev"),
        "hooks": ".githooks",
        "on_path": True,
    }
    assert link.readlink() == clone / "dev"
    assert git(clone, "config", "core.hooksPath") == ".githooks"


def test_setup_from_a_worktree_links_the_main_checkout(home: Path, clone: Path, tmp_path: Path) -> None:
    git(clone, "commit", "-q", "--allow-empty", "-m", "init")
    worktree = tmp_path / "worktree"
    git(clone, "worktree", "add", "-q", str(worktree))

    result = execute(["env", "setup"], worktree)

    assert result["target"] == str(clone / "dev")


def test_a_second_setup_changes_nothing(home: Path, clone: Path) -> None:
    execute(["env", "setup"], clone)

    result = execute(["env", "setup"], clone)

    assert result["ok"] is True
    assert result["linked"] is False


def test_setup_says_when_the_link_is_not_on_the_path(home: Path, clone: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", SYSTEM_PATH)

    result = execute(["env", "setup"], clone)

    assert result["on_path"] is False
    assert str(home / ".local" / "bin") in result["hint"]


@pytest.mark.parametrize("kind", ["file", "other link", "broken link"])
def test_setup_never_replaces_another_dev(home: Path, clone: Path, tmp_path: Path, kind: str) -> None:
    link = home / ".local" / "bin" / "dev"
    link.parent.mkdir(parents=True)
    if kind == "file":
        link.write_text("mine\n")
    else:
        link.symlink_to(tmp_path / ("elsewhere" if kind == "other link" else "gone"))
        (tmp_path / "elsewhere").write_text("")

    result = execute(["env", "setup"], clone)

    assert result["error"] == "path_exists"
    assert result["hint"]
    assert link.is_symlink() == (kind != "file")


def test_setup_outside_a_repo_is_refused(home: Path, tmp_path: Path) -> None:
    result = execute(["env", "setup"], tmp_path)

    assert result["error"] == "command_failed"


def test_a_crash_in_setup_is_reported_as_internal(monkeypatch: pytest.MonkeyPatch) -> None:
    def crash(_: Path) -> None:
        raise ValueError("boom")

    monkeypatch.setattr(dev, "setup", crash)

    assert execute(["env", "setup"], Path()) == {"ok": False, "error": "internal", "message": "ValueError: boom"}


def test_a_refusal_from_the_repo_comes_back_with_its_hint(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(_: Path) -> None:
        raise dev.issue.RefusalError(dev.issue.ErrorCode.USAGE, "no", hint="do this")

    monkeypatch.setattr(dev, "setup", refuse)

    assert execute(["env", "setup"], Path()) == {"ok": False, "error": "usage", "message": "no", "hint": "do this"}


# the launcher


def launch(*argv: str, cwd: Path, path: str | None = None, launcher: Path = REPO / "dev") -> tuple[int, dict]:
    env = {**os.environ, "PATH": path or os.environ["PATH"]}
    proc = subprocess.run([str(launcher), *argv], cwd=cwd, env=env, capture_output=True, text=True, check=False)
    return proc.returncode, json.loads(proc.stdout)


def test_the_launcher_runs_from_outside_a_checkout(tmp_path: Path) -> None:
    status, reply = launch(cwd=tmp_path)

    assert status == 0
    assert "dev env setup" in reply["commands"]


def test_a_refusal_exits_with_1(tmp_path: Path) -> None:
    status, reply = launch("nope", cwd=tmp_path)

    assert status == 1
    assert reply["error"] == "usage"


def test_the_launcher_runs_the_scripts_of_the_checkout_it_stands_in(clone: Path, tmp_path: Path) -> None:
    shutil.copy(REPO / "dev", clone / "dev")
    (clone / "scripts").mkdir()
    (clone / "scripts" / "dev.py").write_text('print(\'{"ok": true, "this": "checkout"}\')\n')
    (clone / "sub").mkdir()

    status, reply = launch(cwd=clone / "sub")

    assert (status, reply) == (0, {"ok": True, "this": "checkout"})


def test_a_repo_that_is_not_blueprint_runs_the_launchers_own_scripts(clone: Path) -> None:
    (clone / "dev").write_text("#!/bin/sh\n")
    (clone / "scripts").mkdir()
    (clone / "scripts" / "dev.py").write_text("raise SystemExit(3)\n")

    status, reply = launch(cwd=clone)

    assert status == 0
    assert "dev env setup" in reply["commands"]


def test_the_launcher_runs_through_a_symlink(tmp_path: Path) -> None:
    link = tmp_path / "bin" / "dev"
    link.parent.mkdir()
    link.symlink_to(os.path.relpath(REPO / "dev", link.parent))  # relative, as ln -s may leave it

    status, reply = launch(cwd=tmp_path, launcher=link)

    assert status == 0
    assert "dev env setup" in reply["commands"]


def test_without_uv_the_launcher_answers_in_the_envelope(tmp_path: Path) -> None:
    assert shutil.which("uv", path=SYSTEM_PATH) is None

    status, reply = launch(cwd=tmp_path, path=SYSTEM_PATH)

    assert status == 1
    assert reply["error"] == "environment"
    assert "Install uv" in reply["hint"]


def test_the_script_runs_as_a_file(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "dev.py"), "nope"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip

    assert proc.returncode == 1
    assert json.loads(proc.stdout)["error"] == "usage"
