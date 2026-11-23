import json
import re
from pathlib import Path

import pytest

from blueprint.cli.command import Command
from blueprint.cli.index import COMMANDS
from blueprint.cli.main import main
from blueprint.cli.reply import ErrorCode, RefusalError

FAILURE_KEYS = {"ok", "error", "message", "hint", "next"}


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict]:
    code = main(list(argv))
    out = capsys.readouterr().out
    assert out.count("\n") == 1, "a reply is exactly one line"
    return code, json.loads(out)


def refusing(code: ErrorCode) -> Command:
    def raise_it(args: list[str]) -> dict[str, object]:
        raise RefusalError(code, "what happened", "what to do instead")

    return Command("test", "refuse", "refuses", raise_it)


def register(monkeypatch: pytest.MonkeyPatch, command: Command) -> None:
    monkeypatch.setitem(COMMANDS, (command.noun, command.verb), command)


def test_status_answers_ok_with_what_can_be_done_next(capsys):
    code, reply = run(capsys, "status", "show")
    assert code == 0
    assert reply["ok"] is True
    assert reply["next"] == [{"command": c.spelling, "about": c.about} for c in COMMANDS.values()]
    assert {"command": "blueprint status show", "about": COMMANDS["status", "show"].about} in reply["next"]


def test_every_command_is_a_noun_and_a_verb(capsys):
    assert all(re.fullmatch(r"blueprint [a-z]+ [a-z]+", command.spelling) for command in COMMANDS.values())


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["nope"],
        ["status"],
        ["show", "status"],
        ["record"],
        ["record", "nope"],
        ["rec", "show"],
        ["record show", "auth"],
        ["record", "show auth"],
    ],
)
def test_unknown_command_says_what_can_be_run(capsys, argv):
    code, reply = run(capsys, *argv)
    assert code == 1
    assert set(reply) == FAILURE_KEYS
    assert reply["error"] == "unknown_command"
    assert "blueprint status show" in reply["hint"]
    assert reply["next"]


def test_unexpected_arguments_are_invalid_input(capsys):
    code, reply = run(capsys, "status", "show", "extra")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "extra" in reply["message"]


@pytest.mark.parametrize("words", list(COMMANDS))
def test_every_command_refuses_an_unknown_flag(capsys, words):
    code, reply = run(capsys, *words, "--no-such-flag")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "--no-such-flag" in reply["message"]


@pytest.mark.parametrize("code", [c for c in ErrorCode if c is not ErrorCode.INTERNAL])
def test_every_refusal_code_uses_the_failure_envelope(capsys, monkeypatch, code):
    register(monkeypatch, refusing(code))
    exit_code, reply = run(capsys, "test", "refuse")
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
    register(monkeypatch, Command("test", "crash", "crashes", crashing))

    code = main(["test", "crash", "arg"])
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
    assert "['test', 'crash', 'arg']" in report


def test_a_crash_still_answers_when_the_details_cannot_be_saved(capsys, monkeypatch, tmp_path):
    not_a_folder = tmp_path / "file"
    not_a_folder.write_text("")
    monkeypatch.setenv("XDG_STATE_HOME", str(not_a_folder))
    register(monkeypatch, Command("test", "crash", "crashes", crashing))

    code, reply = run(capsys, "test", "crash")

    assert code == 1
    assert reply["error"] == "internal"
    assert "could not be saved" in reply["hint"]


@pytest.mark.parametrize("name", ["ok", "error", "message", "hint", "next"])
def test_a_command_cannot_overwrite_the_envelope(capsys, monkeypatch, tmp_path, name):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    register(monkeypatch, Command("test", "clash", "clashes", lambda args: {name: 1}))

    code, reply = run(capsys, "test", "clash")

    assert code == 1
    assert reply["error"] == "internal"


def interrupted(args: list[str]) -> dict[str, object]:
    raise KeyboardInterrupt


def test_an_interrupt_prints_no_traceback(capsys, monkeypatch):
    register(monkeypatch, Command("test", "wait", "waits", interrupted))
    assert main(["test", "wait"]) == 130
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
