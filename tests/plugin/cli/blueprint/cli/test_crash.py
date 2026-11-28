from blueprint.cli.command import Command
from blueprint.cli.main import main
from tests.plugin.cli.blueprint.support import FAILURE_KEYS, parse_reply, register, run


def crashing(args: list[str]) -> dict[str, object]:
    raise ZeroDivisionError("secret detail")


def test_a_crash_is_an_internal_error_with_the_details_in_a_file(capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    register(monkeypatch, Command("test", "crash", "crashes", crashing))

    code = main(["test", "crash", "arg"])
    captured = capsys.readouterr()
    reply = parse_reply(captured.out)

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
