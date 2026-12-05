import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

BIN = Path(__file__).parents[3] / "plugin" / "bin"


SYSTEM_PATH = "/usr/bin:/bin"


def blueprint(
    *args: str, path: str, cwd: Path | None = None, stdin: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["blueprint", *args],
        check=False,
        env={**os.environ, "PATH": f"{BIN}:{path}"},
        cwd=cwd,
        input=stdin,
        capture_output=True,
        text=True,
    )


def test_the_command_runs_by_name_from_any_folder(tmp_path):
    result = blueprint("status", "show", path=os.environ["PATH"], cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "ok"


def test_standard_input_reaches_the_command(tmp_path):
    (tmp_path / ".git").mkdir()
    new = json.dumps({"name": "Sign-in", "short_name": "auth", "types": ["code"]})
    result = blueprint("tree", "init", path=os.environ["PATH"], cwd=tmp_path, stdin=new)
    assert result.returncode == 0, result.stdout
    assert json.loads((tmp_path / "blueprint" / "auth" / "record.json").read_text())["name"] == "Sign-in"


def test_a_refusal_exits_with_1(tmp_path):
    result = blueprint("nope", path=os.environ["PATH"], cwd=tmp_path)
    assert result.returncode == 1
    assert json.loads(result.stdout)["error"] == "unknown_command"


def test_without_uv_the_reply_is_an_environment_error():
    assert shutil.which("uv", path=SYSTEM_PATH) is None
    result = blueprint("status", "show", path=SYSTEM_PATH)
    reply = json.loads(result.stdout)
    assert result.returncode == 1
    assert set(reply) == {"status", "error", "message", "hint", "next"}
    assert reply["status"] == "failed"
    assert reply["error"] == "environment"
    assert "install uv" in reply["hint"]


@pytest.mark.parametrize("status", [1, 2, 143])
def test_when_the_cli_gives_no_reply_the_launcher_answers(tmp_path, status):
    fake_uv = tmp_path / "uv"
    fake_uv.write_text(f"#!/bin/sh\necho 'error: no network' >&2\nexit {status}\n")
    fake_uv.chmod(0o755)
    result = blueprint("status", "show", path=f"{tmp_path}:{SYSTEM_PATH}")
    reply = json.loads(result.stdout)
    assert result.returncode == 1
    assert reply["error"] == "environment"
    assert str(status) in reply["message"]
    assert "no network" in result.stderr


def test_the_command_runs_through_a_symlink(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "blueprint").symlink_to(BIN / "blueprint")
    result = subprocess.run(
        ["blueprint", "status", "show"],
        check=False,
        env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "ok"


def test_a_lock_out_of_step_with_the_script_is_refused_not_rewritten(tmp_path):
    plugin = tmp_path / "plugin"
    shutil.copytree(BIN.parent, plugin, ignore=shutil.ignore_patterns("__pycache__"))
    project = plugin / "cli" / "pyproject.toml"
    project.write_text(project.read_text().replace("pydantic>=2.12", "pydantic>=2.13"))
    lock = plugin / "cli" / "uv.lock"
    before = lock.read_text()

    result = subprocess.run(
        [plugin / "bin" / "blueprint", "status", "show"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert json.loads(result.stdout)["error"] == "environment"
    assert lock.read_text() == before


def test_the_environment_is_kept_in_the_cache_and_nothing_is_written_into_the_plugin(tmp_path):
    plugin = tmp_path / "plugin"
    shutil.copytree(BIN.parent, plugin, ignore=shutil.ignore_patterns("__pycache__", ".venv"))
    files = sorted(plugin.rglob("*"))
    for path in [plugin, *files]:
        path.chmod(path.stat().st_mode & ~0o222)
    cache = tmp_path / "cache"
    try:
        result = subprocess.run(
            [plugin / "bin" / "blueprint", "status", "show"],
            check=False,
            env={**os.environ, "XDG_CACHE_HOME": str(cache)},
            cwd=tmp_path,
            capture_output=True,
            text=True,
        )
        assert sorted(plugin.rglob("*")) == files
    finally:
        for path in [plugin, *plugin.rglob("*")]:
            path.chmod(path.stat().st_mode | 0o200)

    assert json.loads(result.stdout)["status"] == "ok", result.stderr
    assert [p.name for p in (cache / "blueprint" / "env").iterdir()] != []


@pytest.mark.skipif(
    not os.environ.get("BLUEPRINT_LIVE"),
    reason="starts a real Claude Code session; set BLUEPRINT_LIVE=1 to run",
)
def test_claude_code_puts_the_plugin_bin_folder_on_the_path(tmp_path):
    assert shutil.which("blueprint") is None, "the session must be the one to add it"
    result = subprocess.run(
        [
            "claude",
            "-p",
            "Run the shell command `blueprint status show` and reply with its exact output and nothing else.",
            "--plugin-dir",
            str(BIN.parent),
            "--allowedTools",
            "Bash(blueprint status show)",
            "--model",
            "haiku",
        ],
        check=False,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stderr
    assert '"status": "ok"' in result.stdout
