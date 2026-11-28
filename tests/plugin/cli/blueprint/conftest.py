import io
import json
from pathlib import Path

import pytest

from tests.plugin.cli.blueprint.support import run


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def cli(capsys, monkeypatch):
    def call(*argv: str, stdin: object = None) -> tuple[int, dict]:
        text = stdin if isinstance(stdin, str) else json.dumps(stdin)
        monkeypatch.setattr("sys.stdin", io.StringIO(text))
        return run(capsys, *argv)

    return call
