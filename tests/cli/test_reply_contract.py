import json
from pathlib import Path

import pytest

from blueprint.commands import COMMANDS, Command
from blueprint.main import main
from blueprint.reply import ErrorCode, RefusalError

FAILURE_KEYS = {"ok", "error", "message", "hint", "next"}


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict]:
    code = main(list(argv))
    out = capsys.readouterr().out
    assert out.count("\n") == 1, "a reply is exactly one line"
    return code, json.loads(out)


def refusing(code: ErrorCode) -> Command:
    def raise_it(args: list[str]) -> dict[str, object]:
        raise RefusalError(code, "what happened", "what to do instead")

    return Command("refuses", raise_it)


def test_status_answers_ok_with_what_can_be_done_next(capsys):
    code, reply = run(capsys, "status")
    assert code == 0
    assert reply["ok"] is True
    assert reply["next"] == [{"command": f"blueprint {name}", "about": c.about} for name, c in COMMANDS.items()]
    assert {"command": "blueprint status", "about": COMMANDS["status"].about} in reply["next"]


@pytest.mark.parametrize(
    "argv", [[], ["nope"], ["nope", "status"], ["record"], ["record", "nope"], ["rec", "show"], ["record show", "auth"]]
)
def test_unknown_command_says_what_can_be_run(capsys, argv):
    code, reply = run(capsys, *argv)
    assert code == 1
    assert set(reply) == FAILURE_KEYS
    assert reply["error"] == "unknown_command"
    assert "status" in reply["hint"]
    assert reply["next"]


def test_unexpected_arguments_are_invalid_input(capsys):
    code, reply = run(capsys, "status", "extra")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "extra" in reply["message"]


@pytest.mark.parametrize("name", list(COMMANDS))
def test_every_command_refuses_an_unknown_flag(capsys, name):
    code, reply = run(capsys, *name.split(), "--no-such-flag")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "--no-such-flag" in reply["message"]


@pytest.mark.parametrize("code", [c for c in ErrorCode if c is not ErrorCode.INTERNAL])
def test_every_refusal_code_uses_the_failure_envelope(capsys, monkeypatch, code):
    monkeypatch.setitem(COMMANDS, "refuse", refusing(code))
    exit_code, reply = run(capsys, "refuse")
    assert exit_code == 1
    assert set(reply) == FAILURE_KEYS
    assert reply["ok"] is False
    assert reply["error"] == code.value
    assert reply["message"] == "what happened"
    assert reply["hint"] == "what to do instead"


def crashing(args: list[str]) -> dict[str, object]:
    raise ZeroDivisionError("secret detail")


def test_a_crash_is_an_internal_error_with_the_details_in_a_file(capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setitem(COMMANDS, "crash", Command("crashes", crashing))

    code = main(["crash", "arg"])
    captured = capsys.readouterr()
    reply = json.loads(captured.out)

    assert code == 1
    assert set(reply) == FAILURE_KEYS
    assert reply["error"] == "internal"
    assert not captured.err
    assert "Traceback" not in captured.out
    assert "secret detail" not in captured.out
    [saved] = (tmp_path / "blueprint" / "crashes").iterdir()
    assert saved.stat().st_mode & 0o077 == 0, "only the user can read the report"
    assert str(saved) in reply["hint"]
    report = saved.read_text()
    assert "ZeroDivisionError: secret detail" in report
    assert "['crash', 'arg']" in report


def test_a_crash_still_answers_when_the_details_cannot_be_saved(capsys, monkeypatch, tmp_path):
    not_a_folder = tmp_path / "file"
    not_a_folder.write_text("")
    monkeypatch.setenv("XDG_STATE_HOME", str(not_a_folder))
    monkeypatch.setitem(COMMANDS, "crash", Command("crashes", crashing))

    code, reply = run(capsys, "crash")

    assert code == 1
    assert reply["error"] == "internal"
    assert "could not be saved" in reply["hint"]


@pytest.mark.parametrize("name", ["ok", "error", "message", "hint", "next"])
def test_a_command_cannot_overwrite_the_envelope(capsys, monkeypatch, tmp_path, name):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setitem(COMMANDS, "clash", Command("clashes", lambda args: {name: 1}))

    code, reply = run(capsys, "clash")

    assert code == 1
    assert reply["error"] == "internal"


def interrupted(args: list[str]) -> dict[str, object]:
    raise KeyboardInterrupt


def test_an_interrupt_prints_no_traceback(capsys, monkeypatch):
    monkeypatch.setitem(COMMANDS, "wait", Command("waits", interrupted))
    assert main(["wait"]) == 130
    captured = capsys.readouterr()
    assert not captured.out
    assert not captured.err


def test_the_error_codes_are_the_fixed_list():
    assert [c.value for c in ErrorCode] == [
        "invalid_input",
        "unknown_command",
        "not_allowed_now",
        "not_found",
        "conflict",
        "environment",
        "internal",
    ]


def test_the_plugin_manifest_names_the_plugin():
    manifest = Path(__file__).parents[2] / "plugin" / ".claude-plugin" / "plugin.json"
    assert json.loads(manifest.read_text())["name"] == "blueprint"
