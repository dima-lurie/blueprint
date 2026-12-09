import json
import re
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).parents[3] / "plugin"
HOOKS = PLUGIN / "hooks" / "hooks.json"


def groups(event: str) -> list[dict]:
    return json.loads(HOOKS.read_text(encoding="utf-8"))["hooks"][event]


def group_running(event: str, script: str) -> dict:
    [group] = [group for group in groups(event) if group["hooks"][0]["command"].endswith(f"/hooks/{script}")]
    return group


def run_registered(group: dict, tmp_path: Path, stdin: str) -> subprocess.CompletedProcess[str]:
    [hook] = group["hooks"]
    assert hook["type"] == "command"
    # Exec form: Claude Code puts the plugin's folder in place of the variable and runs the command with no shell,
    # so a path with a space stays one argument.
    assert hook["args"] == []
    root = tmp_path / "plugin root"
    root.symlink_to(PLUGIN)
    command = hook["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(root))
    return subprocess.run(
        [command, *hook["args"]], check=False, input=stdin, capture_output=True, text=True, timeout=10
    )


def test_the_plugin_registers_its_three_hooks():
    assert [group["hooks"][0]["command"] for event in ("SessionStart", "PreToolUse") for group in groups(event)] == [
        "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh",
        "${CLAUDE_PLUGIN_ROOT}/hooks/records-note.sh",
        "${CLAUDE_PLUGIN_ROOT}/hooks/records-guard.sh",
    ]


@pytest.mark.parametrize("source", ["startup", "resume", "clear", "fork"])
def test_the_warning_runs_when_a_session_starts(source):
    assert re.fullmatch(group_running("SessionStart", "session-start.sh")["matcher"], source)


def test_the_warning_does_not_run_again_after_a_compaction():
    assert not re.fullmatch(group_running("SessionStart", "session-start.sh")["matcher"], "compact")


def test_the_registered_command_runs_the_hook_from_the_plugin_root(tmp_path):
    result = run_registered(group_running("SessionStart", "session-start.sh"), tmp_path, "{}")
    assert result.returncode == 0, result.stderr
    assert "not usable yet" in json.loads(result.stdout)["systemMessage"]


@pytest.mark.parametrize("source", ["startup", "resume", "clear", "compact", "fork"])
def test_the_records_note_runs_when_a_session_starts_and_after_a_compaction(source):
    assert re.fullmatch(group_running("SessionStart", "records-note.sh")["matcher"], source)


def test_the_registered_records_note_runs_from_the_plugin_root(tmp_path):
    result = run_registered(group_running("SessionStart", "records-note.sh"), tmp_path, "{}")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"])
def test_the_guard_runs_before_each_tool_that_edits_a_file(tool):
    assert tool in group_running("PreToolUse", "records-guard.sh")["matcher"].split("|")


def test_the_registered_guard_runs_from_the_plugin_root(tmp_path):
    record = tmp_path / "repo" / "blueprint" / "top"
    record.mkdir(parents=True)
    (tmp_path / "repo" / ".git").mkdir()
    (record / "record.json").write_text("{}", encoding="utf-8")
    stdin = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(record / "D001.json")}})
    result = run_registered(group_running("PreToolUse", "records-guard.sh"), tmp_path, stdin)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
