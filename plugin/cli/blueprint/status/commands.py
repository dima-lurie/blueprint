import json
from pathlib import Path

from blueprint.cli.args import Usage, parse
from blueprint.cli.command import Command

PLUGIN_MANIFEST = Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"

SHOW = Usage("blueprint status show")


def version() -> str:
    return json.loads(PLUGIN_MANIFEST.read_text())["version"]


def show(args: list[str]) -> dict[str, object]:
    parse(args, SHOW)
    return {"version": version()}


COMMANDS = [Command("status", "show", "Show what can be done now.", show)]
