import json
from pathlib import Path

import pytest

from blueprint.cli.command import Command
from blueprint.cli.index import COMMANDS
from blueprint.cli.main import main

FAILURE_KEYS = {"ok", "error", "message", "hint", "next"}


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict]:
    code = main(list(argv))
    out = capsys.readouterr().out
    assert out.count("\n") == 1, "a reply is exactly one line"
    return code, json.loads(out)


def register(monkeypatch: pytest.MonkeyPatch, command: Command) -> None:
    monkeypatch.setitem(COMMANDS, (command.noun, command.verb), command)


AUTH = {"name": "Sign-in", "short_name": "auth", "types": ["code"]}


SYSTEM = {"name": "Blueprint", "short_name": "blueprint", "types": ["system"]}


CLI = Path(__file__).parents[4] / "plugin" / "cli"


COUNTERS = {"D": 1, "C": 1, "R": 1}


def record_file(repo: Path, short_name: str = "auth") -> Path:
    return repo / "blueprint" / short_name / "record.json"


def edit_record(repo: Path, **changes: object) -> None:
    path = record_file(repo)
    path.write_text(json.dumps(json.loads(path.read_text()) | changes))


def add_unit(repo: Path, unit: str) -> None:
    (repo / "blueprint" / "auth" / f"{unit}.json").write_text(json.dumps({"title": f"unit {unit}"}))
