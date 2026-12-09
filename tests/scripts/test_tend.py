import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import tend
from tend import COMMANDS, execute
from tests.scripts.support import git

REPO = Path(__file__).parents[2]
SYSTEM_PATH = "/usr/bin:/bin"

# Every test in this file is kept off the real git config and Claude Code folder.
pytestmark = pytest.mark.usefixtures("isolated_git", "isolated_claude")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    folder = tmp_path / "home"
    folder.mkdir()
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
    assert "tend issue start <n> <slug>" in result["commands"]
    assert "tend issue next" in result["commands"]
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
    calls = recorder(monkeypatch, tend.issue)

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
    calls = recorder(monkeypatch, tend.release)

    assert execute(argv, Path())["ok"] is True
    assert calls == [sent]


@pytest.mark.parametrize(
    "argv",
    [
        ["nope"],
        ["nope", "start"],
        ["issue"],
        ["issue", "begin", "7"],
        ["env", "setup"],
        ["release", "prepare", "publish", "a" * 40],
    ],
)
def test_other_arguments_are_refused_with_the_list(monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> None:
    calls = recorder(monkeypatch, tend.release)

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


# the launcher


def launch(*argv: str, cwd: Path, path: str | None = None, launcher: Path = REPO / "tend") -> tuple[int, dict]:
    env = {**os.environ, "PATH": path or os.environ["PATH"]}
    proc = subprocess.run([str(launcher), *argv], cwd=cwd, env=env, capture_output=True, text=True, check=False)
    return proc.returncode, json.loads(proc.stdout)


def marked(folder: Path, script: str = 'print(\'{"ok": true, "this": "repo"}\')\n') -> Path:
    """A repo tend acts on: .tend.toml at its root, and its own scripts/tend.py."""
    (folder / "scripts").mkdir(parents=True)
    (folder / ".tend.toml").write_text("")
    (folder / "scripts" / "tend.py").write_text(script)
    return folder


def test_the_launcher_runs_the_scripts_of_the_repo_it_is_run_in(tmp_path: Path) -> None:
    repo = marked(tmp_path / "repo")
    (repo / "a" / "b").mkdir(parents=True)

    assert launch(cwd=repo / "a" / "b") == (0, {"ok": True, "this": "repo"})


def test_the_nearest_tend_toml_wins(tmp_path: Path) -> None:
    marked(tmp_path / "outer")
    inner = marked(tmp_path / "outer" / "inner", script='print(\'{"ok": true, "this": "inner"}\')\n')

    assert launch(cwd=inner) == (0, {"ok": True, "this": "inner"})


def test_this_repo_is_marked(tmp_path: Path) -> None:
    status, reply = launch(cwd=REPO / "tests")

    assert status == 0
    assert "tend issue next" in reply["commands"]


def test_a_refusal_exits_with_1() -> None:
    status, reply = launch("nope", cwd=REPO)

    assert status == 1
    assert reply["error"] == "usage"


def test_outside_a_marked_repo_the_launcher_refuses(clone: Path) -> None:
    (clone / "scripts").mkdir()
    (clone / "scripts" / "tend.py").write_text("raise SystemExit(3)\n")

    status, reply = launch(cwd=clone)

    assert status == 1
    assert reply["error"] == "no_repo"
    assert str(clone.resolve()) in reply["message"]
    assert ".tend.toml" in reply["hint"]


def test_a_marked_repo_without_the_script_is_refused(tmp_path: Path) -> None:
    (tmp_path / ".tend.toml").write_text("")

    status, reply = launch(cwd=tmp_path)

    assert status == 1
    assert reply["error"] == "no_repo"
    assert "scripts/tend.py" in reply["message"]


def test_the_launcher_runs_through_a_symlink(tmp_path: Path) -> None:
    link = tmp_path / "bin" / "tend"
    link.parent.mkdir()
    link.symlink_to(os.path.relpath(REPO / "tend", link.parent))  # relative, as ln -s may leave it
    repo = marked(tmp_path / "repo")

    assert launch(cwd=repo, launcher=link) == (0, {"ok": True, "this": "repo"})


def test_without_uv_the_launcher_answers_in_the_envelope(tmp_path: Path) -> None:
    assert shutil.which("uv", path=SYSTEM_PATH) is None
    repo = marked(tmp_path / "repo")

    status, reply = launch(cwd=repo, path=SYSTEM_PATH)

    assert status == 1
    assert reply["error"] == "environment"
    assert "Install uv" in reply["hint"]


def test_the_script_runs_as_a_file(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "tend.py"), "nope"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip

    assert proc.returncode == 1
    assert json.loads(proc.stdout)["error"] == "usage"


# make setup: the Makefile links the launcher onto the PATH


def make_setup(cwd: Path, home: Path, path: str | None = None) -> subprocess.CompletedProcess[str]:
    shutil.copy(REPO / "Makefile", cwd / "Makefile")
    env = {**os.environ, "HOME": str(home), "PATH": path or os.environ["PATH"]}
    return subprocess.run(["make", "-s", "setup"], cwd=cwd, env=env, capture_output=True, text=True, check=False)


def link(home: Path) -> Path:
    return home / ".local" / "bin" / "tend"


def test_setup_links_dev_and_points_git_at_the_hooks(clone: Path, home: Path) -> None:
    proc = make_setup(clone, home)

    assert proc.returncode == 0, proc.stderr
    assert link(home).readlink() == clone / "tend"
    assert git(clone, "config", "core.hooksPath") == ".githooks"
    assert "linked" in proc.stdout


def test_setup_in_a_worktree_links_the_main_checkout(clone: Path, home: Path, tmp_path: Path) -> None:
    git(clone, "commit", "-q", "--allow-empty", "-m", "init")
    worktree = tmp_path / "blueprint-7-work"
    git(clone, "worktree", "add", "-q", str(worktree))

    proc = make_setup(worktree, home)

    assert proc.returncode == 0, proc.stderr
    assert link(home).readlink() == clone / "tend"


def test_a_second_setup_changes_nothing(clone: Path, home: Path) -> None:
    make_setup(clone, home)

    proc = make_setup(clone, home)

    assert proc.returncode == 0, proc.stderr
    assert "already links" in proc.stdout
    assert link(home).readlink() == clone / "tend"


def test_setup_says_when_the_link_is_not_on_the_path(clone: Path, home: Path) -> None:
    uv = Path(shutil.which("uv") or "uv").parent
    proc = make_setup(clone, home, path=f"{uv}{os.pathsep}/usr/bin{os.pathsep}/bin")

    assert proc.returncode == 0, proc.stderr
    assert "add " in proc.stdout
    assert "to PATH" in proc.stdout


def test_setup_with_the_link_on_the_path_says_nothing_of_it(clone: Path, home: Path) -> None:
    proc = make_setup(clone, home, path=f"{link(home).parent}{os.pathsep}{os.environ['PATH']}")

    assert "to PATH" not in proc.stdout


@pytest.mark.parametrize("kind", ["file", "other link", "broken link"])
def test_setup_never_replaces_another_dev(clone: Path, home: Path, tmp_path: Path, kind: str) -> None:
    there = link(home)
    there.parent.mkdir(parents=True)
    if kind == "file":
        there.write_text("mine\n")
    else:
        (tmp_path / "elsewhere").write_text("")
        there.symlink_to(tmp_path / ("elsewhere" if kind == "other link" else "gone"))

    proc = make_setup(clone, home)

    assert proc.returncode != 0
    assert "is not a link to" in proc.stderr
    assert there.is_symlink() == (kind != "file")
    assert not git(clone, "config", "--default", "", "core.hooksPath")


def test_setup_without_uv_stops_first(clone: Path, home: Path) -> None:
    assert shutil.which("uv", path="/usr/bin:/bin") is None

    proc = make_setup(clone, home, path="/usr/bin:/bin")

    assert proc.returncode != 0
    assert "uv is not installed" in proc.stderr
    assert not link(home).is_symlink()
