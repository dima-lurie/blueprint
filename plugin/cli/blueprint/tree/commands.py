from blueprint.cli.args import Usage, parse
from blueprint.cli.command import Command
from blueprint.record.commands import created
from blueprint.shared import repo
from blueprint.tree.store import TREE_INIT

INIT = Usage(f"{TREE_INIT}, with the top record as JSON on standard input")


def init(args: list[str]) -> dict[str, object]:
    parse(args, INIT)
    return created(repo.repo_root(), None)


COMMANDS = [
    Command(
        "tree",
        "init",
        "Create the top record of the tree from JSON on standard input, as `record create` takes it.",
        init,
    ),
]
