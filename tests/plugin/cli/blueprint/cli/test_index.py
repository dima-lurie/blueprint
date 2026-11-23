import re

from blueprint.cli.index import COMMANDS
from tests.plugin.cli.blueprint.support import run


def test_every_command_is_a_noun_and_a_verb():
    assert all(re.fullmatch(r"blueprint [a-z]+ [a-z]+", command.spelling) for command in COMMANDS.values())


def test_every_reply_names_every_command_as_next(capsys):
    _, reply = run(capsys, "status", "show")
    assert reply["next"] == [{"command": c.spelling, "about": c.about} for c in COMMANDS.values()]
