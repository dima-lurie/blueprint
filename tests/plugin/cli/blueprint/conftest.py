import io
import json
from pathlib import Path

import pytest

from blueprint.cli.main import main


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
        code = main(list(argv))
        out = capsys.readouterr().out
        assert out.count("\n") == 1, "a reply is exactly one line"
        return code, json.loads(out)

    return call
