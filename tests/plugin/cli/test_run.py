import json
import runpy
import sys
import tomllib
from pathlib import Path

import pytest

CLI = Path(__file__).parents[3] / "plugin" / "cli"
REPO = CLI.parents[1]


def locked_versions(lock: Path) -> dict[str, str]:
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["package"]
    # The project itself is in its own lock, with no source on an index; only what is installed counts.
    return {p["name"]: p["version"] for p in packages if "version" in p and "registry" in p.get("source", {})}


def test_the_tests_run_against_the_dependency_versions_the_plugin_ships():
    shipped = locked_versions(CLI / "uv.lock")
    tested = locked_versions(REPO / "uv.lock")
    assert "pydantic" in shipped
    assert shipped.items() <= tested.items()


@pytest.mark.parametrize(("argv", "status"), [(["status", "show"], 0), (["status", "show", "extra"], 1)])
def test_run_exits_with_the_status_of_the_reply(monkeypatch, capsys, argv, status):
    monkeypatch.setattr(sys, "argv", [str(CLI / "run.py"), *argv])
    with pytest.raises(SystemExit) as exited:
        runpy.run_path(str(CLI / "run.py"), run_name="__main__")
    assert exited.value.code == status
    assert json.loads(capsys.readouterr().out)["status"] == ("ok" if status == 0 else "failed")
