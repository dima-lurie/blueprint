import json
import os
import shutil
import stat
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from gate import gate
from gate.gate import execute

REPO = Path(__file__).parents[3]
SCRIPT = REPO / "scripts" / "gate" / "gate.py"
REPO_TABLE = '[repo]\nowner = "octocat"\nproject = 7\n'


def write(folder: Path, gate_table: str | None) -> Path:
    text = REPO_TABLE if gate_table is None else f"{REPO_TABLE}[gate]\n{gate_table}"
    (folder / ".caliper.toml").write_text(text)
    return folder


def test_unset_names_the_variables_of_the_table(tmp_path: Path) -> None:
    folder = write(tmp_path, 'unset = ["MY_LIVE", "_OTHER2"]\n')

    assert execute(["unset"], folder) == {"ok": True, "unset": ["MY_LIVE", "_OTHER2"]}


def test_an_empty_list_clears_nothing(tmp_path: Path) -> None:
    assert execute(["unset"], write(tmp_path, "unset = []\n")) == {"ok": True, "unset": []}


def test_a_missing_table_is_refused(tmp_path: Path) -> None:
    reply = execute(["unset"], write(tmp_path, None))

    assert reply["error"] == "bad_settings"
    assert reply["field"] == "gate"


@pytest.mark.parametrize(
    ("table", "field"),
    [
        ("", "gate.unset"),
        ('unset = []\nclear = ["X"]\n', "gate.clear"),
        ('unset = "MY_LIVE"\n', "gate.unset"),
        ('unset = ["MY LIVE"]\n', "gate.unset"),
        ('unset = ["1ST"]\n', "gate.unset"),
        ('unset = ["A=B"]\n', "gate.unset"),
        ("unset = [1]\n", "gate.unset"),
    ],
)
def test_a_bad_table_is_refused_naming_the_key(tmp_path: Path, table: str, field: str) -> None:
    reply = execute(["unset"], write(tmp_path, table))

    assert reply["ok"] is False
    assert reply["error"] == "bad_settings"
    assert reply["field"] == field


@pytest.mark.parametrize("argv", [[], ["unset", "extra"], ["clear"], ["--unset"]])
def test_anything_but_unset_is_refused(tmp_path: Path, argv: list[str]) -> None:
    reply = execute(argv, write(tmp_path, "unset = []\n"))

    assert reply["error"] == "usage"
    assert "gate.py unset" in reply["hint"]


def test_a_crash_is_reported_as_internal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def crash(values: dict[str, object]) -> list[str]:
        raise ValueError(values)

    monkeypatch.setattr(gate, "parse_gate", crash)
    reply = execute(["unset"], write(tmp_path, "unset = []\n"))

    assert reply["error"] == "internal"
    assert "gate.py" in reply["hint"]


def test_the_repos_own_and_the_example_tables_are_valid() -> None:
    assert "BLUEPRINT_LIVE" in execute(["unset"], REPO)["unset"]
    example = tomllib.loads((REPO / ".caliper.example.toml").read_text())
    assert gate.parse_gate(example["gate"]) == ["EXAMPLE_LIVE"]


def test_the_script_prints_one_json_object_and_exits_by_its_status(tmp_path: Path) -> None:
    folder = write(tmp_path, 'unset = ["MY_LIVE"]\n')
    for argv, code in ((["unset"], 0), (["nope"], 1)):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *argv], cwd=folder, check=False, capture_output=True, text=True
        )
        assert result.returncode == code
        assert json.loads(result.stdout)["ok"] is (code == 0)


# .githooks/pytest: the hook that runs the tests clears the variables `[gate] unset` names.

FAKE_UV = """#!/bin/sh
# Runs gate.py for real; in place of the tests, prints the variables they would see.
case "$*" in
  "run scripts/gate/gate.py unset") exec "{python}" scripts/gate/gate.py unset ;;
  *"-m pytest"*) env | grep -E '^(MY_LIVE|MY_OTHER|KEPT|PYTEST_ADDOPTS)=' > seen.txt ;;
esac
exit 0
"""


@pytest.fixture
def hooked(tmp_path: Path) -> Path:
    """A git repo with this repo's .githooks/pytest and gate.py, and a uv that stands in for the tools."""
    repo = tmp_path / "repo"
    for name in (".githooks/pytest", ".githooks/isolate.sh", "scripts/gate/gate.py", "scripts/core/settings.py"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, repo / name)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uv = bin_dir / "uv"
    uv.write_text(FAKE_UV.format(python=sys.executable))
    uv.chmod(uv.stat().st_mode | stat.S_IEXEC)
    return repo


def run_hook(repo: Path) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "PATH": f"{repo.parent / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "MY_LIVE": "1",
        "MY_OTHER": "1",
        "KEPT": "1",
        "PYTEST_ADDOPTS": "-x",
    }
    return subprocess.run(["sh", ".githooks/pytest"], cwd=repo, env=env, check=False, capture_output=True, text=True)


def test_the_hook_clears_the_variables_the_table_names_and_keeps_the_rest(hooked: Path) -> None:
    write(hooked, 'unset = ["MY_LIVE", "MY_OTHER"]\n')

    result = run_hook(hooked)

    assert result.returncode == 0, result.stderr
    assert (hooked / "seen.txt").read_text().split() == ["KEPT=1"]


def test_the_hook_stops_before_the_tests_on_a_bad_table(hooked: Path) -> None:
    write(hooked, 'unset = ["NOT OK"]\n')

    result = run_hook(hooked)

    assert result.returncode == 1
    assert json.loads(result.stderr)["field"] == "gate.unset"
    assert not (hooked / "seen.txt").exists()
