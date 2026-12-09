import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from core import caliper
from core.caliper import COMMANDS, execute
from tests.scripts.support import git

REPO = Path(__file__).parents[3]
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
    assert "caliper issue start <n> <slug>" in result["commands"]
    assert "caliper issue next" in result["commands"]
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
    calls = recorder(monkeypatch, caliper.issue)

    assert execute(argv, Path()) == {"ok": True, "ran": sent}
    assert calls == [sent]


@pytest.mark.parametrize(
    ("argv", "sent"), [(["project", "sync"], ["sync"]), (["project", "sync", "--dry-run"], ["sync", "--dry-run"])]
)
def test_a_project_command_goes_to_project_py(
    monkeypatch: pytest.MonkeyPatch, argv: list[str], sent: list[str]
) -> None:
    calls = recorder(monkeypatch, caliper.project)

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
    calls = recorder(monkeypatch, caliper.release)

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
    calls = recorder(monkeypatch, caliper.release)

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


def launch(*argv: str, cwd: Path, path: str | None = None, launcher: Path = REPO / "caliper") -> tuple[int, dict]:
    env = {**os.environ, "PATH": path or os.environ["PATH"]}
    proc = subprocess.run([str(launcher), *argv], cwd=cwd, env=env, capture_output=True, text=True, check=False)
    return proc.returncode, json.loads(proc.stdout)


def marked(folder: Path, script: str = 'print(\'{"ok": true, "this": "repo"}\')\n') -> Path:
    """A repo caliper acts on: .caliper.toml at its root, and its own scripts/core/caliper.py."""
    (folder / "scripts" / "core").mkdir(parents=True)
    (folder / ".caliper.toml").write_text("")
    (folder / "scripts" / "core" / "caliper.py").write_text(script)
    return folder


def test_the_launcher_runs_the_scripts_of_the_repo_it_is_run_in(tmp_path: Path) -> None:
    repo = marked(tmp_path / "repo")
    (repo / "a" / "b").mkdir(parents=True)

    assert launch(cwd=repo / "a" / "b") == (0, {"ok": True, "this": "repo"})


def test_the_nearest_caliper_toml_wins(tmp_path: Path) -> None:
    marked(tmp_path / "outer")
    inner = marked(tmp_path / "outer" / "inner", script='print(\'{"ok": true, "this": "inner"}\')\n')

    assert launch(cwd=inner) == (0, {"ok": True, "this": "inner"})


def test_this_repo_is_marked(tmp_path: Path) -> None:
    status, reply = launch(cwd=REPO / "tests")

    assert status == 0
    assert "caliper issue next" in reply["commands"]


def test_a_refusal_exits_with_1() -> None:
    status, reply = launch("nope", cwd=REPO)

    assert status == 1
    assert reply["error"] == "usage"


def test_outside_a_marked_repo_the_launcher_refuses(clone: Path) -> None:
    (clone / "scripts" / "core").mkdir(parents=True)
    (clone / "scripts" / "core" / "caliper.py").write_text("raise SystemExit(3)\n")

    status, reply = launch(cwd=clone)

    assert status == 1
    assert reply["error"] == "no_repo"
    assert str(clone.resolve()) in reply["message"]
    assert ".caliper.toml" in reply["hint"]


def test_a_marked_repo_without_the_script_is_refused(tmp_path: Path) -> None:
    (tmp_path / ".caliper.toml").write_text("")

    status, reply = launch(cwd=tmp_path)

    assert status == 1
    assert reply["error"] == "no_repo"
    assert "scripts/core/caliper.py" in reply["message"]


def test_a_git_repo_inside_a_marked_repo_is_refused(tmp_path: Path) -> None:
    outer = marked(tmp_path / "outer")
    nested = outer / "vendor" / "other"
    nested.mkdir(parents=True)
    git(nested, "init", "-q")

    status, reply = launch(cwd=nested)

    assert status == 1
    assert reply["error"] == "nested_repo"
    assert str(nested.resolve()) in reply["message"]


def test_a_caliper_toml_above_the_git_repo_is_not_its_own(tmp_path: Path) -> None:
    home = marked(tmp_path / "home")  # a dotfiles repo, say, with its own caliper
    repo = home / "code" / "project"
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    (repo / "src").mkdir()

    status, reply = launch(cwd=repo / "src")

    assert status == 1
    assert reply["error"] == "nested_repo"


def test_a_marked_git_repo_runs_from_any_of_its_folders(clone: Path) -> None:
    marked(clone)
    (clone / "a").mkdir()

    assert launch(cwd=clone / "a") == (0, {"ok": True, "this": "repo"})


@pytest.mark.parametrize("name", ['say "hi"', "back\\slash"])
def test_a_path_with_a_quote_or_backslash_is_refused_in_valid_json(tmp_path: Path, name: str) -> None:
    folder = marked(tmp_path / name)

    status, reply = launch(cwd=folder)

    assert status == 1
    assert reply["error"] == "bad_path"


def test_the_launcher_runs_through_a_symlink(tmp_path: Path) -> None:
    link = tmp_path / "bin" / "caliper"
    link.parent.mkdir()
    link.symlink_to(os.path.relpath(REPO / "caliper", link.parent))  # relative, as ln -s may leave it
    repo = marked(tmp_path / "repo")

    assert launch(cwd=repo, launcher=link) == (0, {"ok": True, "this": "repo"})


def test_without_uv_the_launcher_answers_in_the_envelope(tmp_path: Path) -> None:
    assert shutil.which("uv", path=SYSTEM_PATH) is None
    repo = marked(tmp_path / "repo")

    status, reply = launch(cwd=repo, path=SYSTEM_PATH)

    assert status == 1
    assert reply["error"] == "environment"
    assert "Install uv" in reply["hint"]


@pytest.mark.parametrize("status", [0, 2])
def test_when_uv_gives_no_reply_the_launcher_answers(tmp_path: Path, status: int) -> None:
    fake = tmp_path / "bin" / "uv"
    fake.parent.mkdir()
    fake.write_text(f"#!/bin/sh\necho 'error: no network' >&2\nexit {status}\n")
    fake.chmod(0o755)
    repo = marked(tmp_path / "repo")

    proc = subprocess.run(
        [str(REPO / "caliper")], cwd=repo, env={**os.environ, "PATH": f"{fake.parent}:{SYSTEM_PATH}"},
        capture_output=True, text=True, check=False,
    )  # fmt: skip

    assert proc.returncode == 1
    reply = json.loads(proc.stdout)
    assert reply["error"] == "environment"
    assert f"exit status {status}" in reply["message"]
    assert "no network" in proc.stderr


def test_a_reply_keeps_the_scripts_exit_status(tmp_path: Path) -> None:
    repo = marked(tmp_path / "repo", script="print('{\"ok\": false}'); raise SystemExit(1)\n")

    assert launch(cwd=repo) == (1, {"ok": False})


def test_the_script_runs_as_a_file(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "core" / "caliper.py"), "nope"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip

    assert proc.returncode == 1
    assert json.loads(proc.stdout)["error"] == "usage"


# make setup: the Makefile sets up the clone and links the launcher onto the PATH


def make_setup(cwd: Path, home: Path, path: str | None = None) -> subprocess.CompletedProcess[str]:
    shutil.copy(REPO / "Makefile", cwd / "Makefile")
    env = {**os.environ, "HOME": str(home), "PATH": path or os.environ["PATH"]}
    return subprocess.run(["make", "-s", "setup"], cwd=cwd, env=env, capture_output=True, text=True, check=False)


def link(home: Path) -> Path:
    return home / ".local" / "bin" / "caliper"


def hooks(clone: Path) -> str:
    return git(clone, "config", "--default", "", "core.hooksPath")


@pytest.fixture
def with_caliper(clone: Path) -> Path:
    (clone / "caliper").write_text("#!/bin/sh\n")
    return clone


def test_setup_links_caliper_and_points_git_at_the_hooks(with_caliper: Path, home: Path) -> None:
    proc = make_setup(with_caliper, home)

    assert proc.returncode == 0, proc.stderr
    assert link(home).readlink() == with_caliper / "caliper"
    assert hooks(with_caliper) == ".githooks"
    assert "linked" in proc.stdout


def test_setup_in_a_worktree_links_the_main_checkout(with_caliper: Path, home: Path, tmp_path: Path) -> None:
    git(with_caliper, "add", "caliper")
    git(with_caliper, "commit", "-q", "-m", "init")
    worktree = tmp_path / "blueprint-7-work"
    git(with_caliper, "worktree", "add", "-q", str(worktree))

    proc = make_setup(worktree, home)

    assert proc.returncode == 0, proc.stderr
    assert link(home).readlink() == with_caliper / "caliper"
    assert hooks(worktree) == ".githooks"


def test_a_second_setup_changes_nothing(with_caliper: Path, home: Path) -> None:
    make_setup(with_caliper, home)

    proc = make_setup(with_caliper, home)

    assert proc.returncode == 0, proc.stderr
    assert "already there" in proc.stdout
    assert link(home).readlink() == with_caliper / "caliper"


@pytest.mark.parametrize("kind", ["file", "other clone's caliper"])
def test_a_caliper_already_on_the_path_is_kept_and_the_clone_is_still_set_up(
    with_caliper: Path, home: Path, tmp_path: Path, kind: str
) -> None:
    there = link(home)
    there.parent.mkdir(parents=True)
    if kind == "file":
        there.write_text("mine\n")
    else:
        (tmp_path / "other").write_text("")
        there.symlink_to(tmp_path / "other")

    proc = make_setup(with_caliper, home)

    assert proc.returncode == 0, proc.stderr
    assert "already there" in proc.stdout
    assert hooks(with_caliper) == ".githooks"
    if kind == "file":
        assert there.read_text() == "mine\n"
    else:
        assert there.readlink() == tmp_path / "other"


def test_a_broken_caliper_link_is_replaced_and_reported(with_caliper: Path, home: Path, tmp_path: Path) -> None:
    there = link(home)
    there.parent.mkdir(parents=True)
    there.symlink_to(tmp_path / "deleted-clone" / "caliper")

    proc = make_setup(with_caliper, home)

    assert proc.returncode == 0, proc.stderr
    assert there.readlink() == with_caliper / "caliper"
    assert f"replaced the broken link {there}, to {tmp_path / 'deleted-clone' / 'caliper'}" in proc.stdout
    assert hooks(with_caliper) == ".githooks"


def test_setup_says_when_the_link_is_not_on_the_path(with_caliper: Path, home: Path) -> None:
    uv = Path(shutil.which("uv") or "uv").parent
    proc = make_setup(with_caliper, home, path=f"{uv}{os.pathsep}/usr/bin{os.pathsep}/bin")

    assert proc.returncode == 0, proc.stderr
    assert f"add {home / '.local' / 'bin'} to PATH" in proc.stdout


def test_setup_with_the_link_on_the_path_says_nothing_of_it(with_caliper: Path, home: Path) -> None:
    proc = make_setup(with_caliper, home, path=f"{link(home).parent}{os.pathsep}{os.environ['PATH']}")

    assert proc.returncode == 0, proc.stderr
    assert "to PATH" not in proc.stdout


def test_setup_without_caliper_in_the_main_checkout_stops_before_anything(clone: Path, home: Path) -> None:
    proc = make_setup(clone, home)

    assert proc.returncode != 0
    assert f"make setup failed: {clone}/caliper does not exist" in proc.stderr
    assert not link(home).is_symlink()
    assert not hooks(clone)


def test_setup_outside_a_git_clone_stops_before_anything(home: Path, tmp_path: Path) -> None:
    folder = tmp_path / "unzipped"
    folder.mkdir()
    (folder / "caliper").write_text("")

    proc = make_setup(folder, home)

    assert proc.returncode != 0
    assert "is not in a git clone" in proc.stderr
    assert not link(home).is_symlink()


def test_setup_without_uv_stops_first(with_caliper: Path, home: Path) -> None:
    assert shutil.which("uv", path=SYSTEM_PATH) is None

    proc = make_setup(with_caliper, home, path=SYSTEM_PATH)

    assert proc.returncode != 0
    assert "make setup failed: uv is not installed" in proc.stderr
    assert not link(home).is_symlink()
    assert not hooks(with_caliper)
