from blueprint.cli.command import Command
from blueprint.cli.reply import NextAction
from blueprint.record.commands import COMMANDS as RECORD
from blueprint.status.commands import COMMANDS as STATUS

COMMANDS: dict[tuple[str, str], Command] = {(command.noun, command.verb): command for command in (*STATUS, *RECORD)}


def next_actions() -> list[NextAction]:
    return [NextAction(command.spelling, command.about) for command in COMMANDS.values()]
