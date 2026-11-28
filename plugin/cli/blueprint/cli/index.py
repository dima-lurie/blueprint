from blueprint.cli.command import Command
from blueprint.cli.reply import NextAction
from blueprint.outline.commands import COMMANDS as OUTLINE
from blueprint.record.commands import COMMANDS as RECORD
from blueprint.status.commands import COMMANDS as STATUS
from blueprint.unit.commands import COMMANDS as UNIT

COMMANDS: dict[tuple[str, str], Command] = {
    (command.noun, command.verb): command for command in (*STATUS, *RECORD, *UNIT, *OUTLINE)
}


def next_actions() -> list[NextAction]:
    return [NextAction(command.spelling, command.about) for command in COMMANDS.values()]
