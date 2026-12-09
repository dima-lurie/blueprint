import json
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).parents[3] / "plugin"
HOOK = PLUGIN / "hooks" / "records-guard.sh"
# The hook needs nothing beyond the system's own tools: no uv, no Python.
SYSTEM_PATH = "/usr/bin:/bin"


def guard(stdin: str) -> str:
    result = subprocess.run(
        [HOOK], check=False, env={"PATH": SYSTEM_PATH}, input=stdin, capture_output=True, text=True, timeout=10
    )
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    return result.stdout


def call(file_path: str, cwd: Path | str = "/", tool: str = "Edit") -> str:
    # What Claude Code sends a PreToolUse hook on standard input, with the fields around the path.
    return json.dumps(
        {
            "session_id": "s",
            "cwd": str(cwd),
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": {"file_path": file_path, "old_string": "a", "new_string": "b"},
            "tool_use_id": "t",
        }
    )


def denied(stdin: str) -> bool:
    output = guard(stdin)
    if not output:
        return False
    decision = json.loads(output)["hookSpecificOutput"]
    assert decision["hookEventName"] == "PreToolUse"
    assert decision["permissionDecision"] == "deny"
    assert "blueprint unit revise" in decision["permissionDecisionReason"]
    return True


@pytest.fixture
def repo(tmp_path) -> Path:
    repo = tmp_path / "a repo"
    record = repo / "blueprint" / "top"
    record.mkdir(parents=True)
    (repo / ".git").mkdir()
    (record / "record.json").write_text("{}", encoding="utf-8")
    (record / "D001.json").write_text("{}", encoding="utf-8")
    return repo


@pytest.mark.parametrize("name", ["D001.json", "D002.json", "record.json", "outline.json", "notes.md"])
@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"])
def test_a_file_in_a_record_folder_is_denied(repo, name, tool):
    assert denied(call(str(repo / "blueprint" / "top" / name), tool=tool))


def test_a_record_json_that_would_start_a_new_record_is_denied(repo):
    assert denied(call(str(repo / "blueprint" / "top" / "new" / "deeper" / "record.json")))


@pytest.mark.parametrize(
    "path",
    ["blueprint/top/D001.json", "./src/../blueprint/top/D001.json", "blueprint//top/./D001.json"],
)
def test_a_path_is_read_against_cwd_with_its_dots_taken_out(repo, path):
    assert denied(call(path, cwd=repo))


def test_a_path_through_a_symlink_is_denied(repo, tmp_path):
    (tmp_path / "link").symlink_to(repo / "blueprint" / "top")
    assert denied(call(str(tmp_path / "link" / "D001.json")))


def test_a_repository_reached_through_a_symlink_is_denied(repo, tmp_path):
    (tmp_path / "linked repo").symlink_to(repo)
    assert denied(call(str(tmp_path / "linked repo" / "blueprint" / "top" / "D001.json")))


@pytest.mark.parametrize(
    "path",
    [
        "src/main.py",
        "blueprint/README.md",
        "blueprint/notes/D001.json",
        "elsewhere/top/record.json",
        "blueprint/top/../../src/D001.json",
    ],
)
def test_a_file_that_is_not_part_of_a_record_is_left_alone(repo, path):
    assert not denied(call(str(repo / path)))


def test_a_record_folder_outside_any_repository_is_left_alone(tmp_path):
    record = tmp_path / "blueprint" / "top"
    record.mkdir(parents=True)
    (record / "record.json").write_text("{}", encoding="utf-8")
    assert not denied(call(str(record / "D001.json")))


def test_a_nested_repository_answers_for_its_own_files(repo):
    nested = repo / "blueprint" / "top" / "vendored"
    (nested / ".git").mkdir(parents=True)
    assert not denied(call(str(nested / "D001.json")))


def test_only_the_path_of_the_tool_input_is_read(repo):
    content = json.dumps({"file_path": str(repo / "blueprint" / "top" / "D001.json")})
    stdin = json.dumps(
        {
            "file_path": str(repo / "blueprint" / "top" / "D001.json"),
            "cwd": "/",
            "tool_input": {"content": content, "edits": [{"file_path": "x"}], "file_path": str(repo / "src" / "a")},
        }
    )
    assert not denied(stdin)


def test_the_path_is_read_from_minified_and_from_indented_json(repo):
    path = str(repo / "blueprint" / "top" / "D001.json")
    assert denied(json.dumps({"tool_input": {"file_path": path}}, separators=(",", ":")))
    assert denied(json.dumps({"tool_input": {"replace_all": False, "file_path": path}}, indent=2))


def test_an_escaped_slash_and_quote_are_read_as_written(tmp_path):
    repo = tmp_path / 'a "quoted" repo'
    record = repo / "blueprint" / "top"
    record.mkdir(parents=True)
    (repo / ".git").mkdir()
    (record / "record.json").write_text("{}", encoding="utf-8")
    # json.dumps escapes the quotes; a slash it leaves as it is, so it is escaped here, as JSON allows.
    stdin = json.dumps({"tool_input": {"file_path": str(record / "D001.json")}}).replace("/", "\\/")
    assert "\\/" in stdin
    assert '\\"quoted\\"' in stdin
    assert denied(stdin)


@pytest.mark.parametrize(
    "stdin",
    [
        "",
        "not json",
        json.dumps({"tool_input": {}}),
        json.dumps({"tool_input": {"file_path": 7}}),
        json.dumps({"tool_input": {"file_path": "relative/D001.json"}}),
        json.dumps({"tool_input": {"file_path": "/a\nb/D001.json"}}),
    ],
    ids=["empty", "not json", "no path", "not a string", "relative without cwd", "control character"],
)
def test_a_call_it_cannot_read_is_left_alone(stdin):
    assert not denied(stdin)
