from blueprint.cli.index import COMMANDS
from pathlib import Path
import json
from tests.plugin.cli.blueprint.support import run


def test_status_answers_ok_with_what_can_be_done_next(capsys):
    code, reply = run(capsys, "status", "show")
    assert code == 0
    assert reply["ok"] is True
    assert reply["next"] == [{"command": c.spelling, "about": c.about} for c in COMMANDS.values()]
    assert {"command": "blueprint status show", "about": COMMANDS["status", "show"].about} in reply["next"]


def test_unexpected_arguments_are_invalid_input(capsys):
    code, reply = run(capsys, "status", "show", "extra")
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "extra" in reply["message"]


def test_the_plugin_manifest_names_the_plugin():
    manifest = Path(__file__).parents[5] / "plugin" / ".claude-plugin" / "plugin.json"
    assert json.loads(manifest.read_text())["name"] == "blueprint"
