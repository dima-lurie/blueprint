import json
import re
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).parents[3] / "plugin"
HOOKS = PLUGIN / "hooks" / "hooks.json"


def session_start_hooks() -> list[dict]:
    return json.loads(HOOKS.read_text(encoding="utf-8"))["hooks"]["SessionStart"]


@pytest.mark.parametrize("source", ["startup", "resume", "clear", "fork"])
def test_the_warning_runs_when_a_session_starts(source):
    [group] = session_start_hooks()
    assert re.fullmatch(group["matcher"], source)


def test_the_warning_does_not_run_again_after_a_compaction():
    [group] = session_start_hooks()
    assert not re.fullmatch(group["matcher"], "compact")


def test_the_registered_command_runs_the_hook_from_the_plugin_root(tmp_path):
    [group] = session_start_hooks()
    [hook] = group["hooks"]
    assert hook["type"] == "command"
    # Exec form: Claude Code puts the plugin's folder in place of the variable and runs the command with no shell,
    # so a path with a space stays one argument.
    assert hook["args"] == []
    root = tmp_path / "plugin root"
    root.symlink_to(PLUGIN)
    command = hook["command"].replace("${CLAUDE_PLUGIN_ROOT}", str(root))
    result = subprocess.run([command, *hook["args"]], check=False, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert "not usable yet" in json.loads(result.stdout)["systemMessage"]
