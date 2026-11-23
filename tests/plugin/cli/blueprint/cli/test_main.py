from blueprint.cli.command import Command
from blueprint.cli.index import COMMANDS
from blueprint.cli.main import main
from blueprint.cli.reply import ErrorCode, RefusalError
import pytest
import re
from tests.plugin.cli.blueprint.support import FAILURE_KEYS, register, run


def refusing(code: ErrorCode) -> Command:
    def raise_it(args: list[str]) -> dict[str, object]:
        raise RefusalError(code, "what happened", "what to do instead")

    return Command("test", "refuse", "refuses", raise_it)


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
