import re

from blueprint.shared.described import DescribedEnum


class Kind(DescribedEnum):
    DECISION = "D", "A decision: what was chosen, and why."
    CONSTRAINT = "C", "A constraint: what must hold, and why."
    REJECTED = "R", "A rejected approach: what was considered and not chosen, and why."


# One spelling for each number from 1: D001 and D0001 would otherwise be two files for one unit.
UNIT_ID = re.compile(f"[{''.join(Kind)}](?:00[1-9]|0[1-9][0-9]|[1-9][0-9]{{2,}})")
UNIT_ID_SHAPE = (
    f"{', '.join(list(Kind)[:-1])} or {list(Kind)[-1]} and a number padded to three digits, such as {Kind.DECISION}003"
)
