from blueprint.record.model import RecordFile
from blueprint.unit.model import UnitFile, kind_order

INDENT = "  "


def unit_lines(unit: UnitFile, depth: int, show_of: bool) -> list[str]:
    inner = INDENT * (depth + 1)
    lines = [f"{INDENT * depth}{unit.id} {unit.title}", f"{inner}{unit.statement}", f"{inner}Why: {unit.why}"]
    if show_of and unit.of is not None:
        lines.append(f"{inner}Of: {unit.of}")
    return lines


def in_loop(number: str, units: dict[str, UnitFile]) -> bool:
    seen = set()
    current = units[number].of
    while current in units and current not in seen:
        if current == number:
            return True
        seen.add(current)
        current = units[current].of
    return False


def top_level(units: dict[str, UnitFile]) -> list[str]:
    # A unit whose of names no unit here, or whose of leads back to itself, can only be hand-edited into
    # the record; it is shown at the top with its Of: line, so no unit is ever left out of the text.
    return sorted(
        (number for number, unit in units.items() if unit.of not in units or in_loop(number, units)),
        key=kind_order,
    )


def tree(units: dict[str, UnitFile]) -> list[list[str]]:
    tops = top_level(units)
    children: dict[str, list[str]] = {}
    for number in sorted(units, key=kind_order):
        parent = units[number].of
        if number not in tops and parent is not None:
            children.setdefault(parent, []).append(number)
    blocks: list[list[str]] = []
    # A stack, not a call per level: a chain of units may be deeper than Python lets calls nest.
    waiting = [(number, 0) for number in reversed(tops)]
    while waiting:
        number, depth = waiting.pop()
        blocks.append(unit_lines(units[number], depth, show_of=depth == 0))
        waiting.extend((child, depth + 1) for child in reversed(children.get(number, [])))
    return blocks


def as_text(record: RecordFile, units: dict[str, UnitFile], faulty: list[str], flat: bool) -> str:
    blocks = [unit_lines(unit, 0, show_of=True) for unit in units.values()] if flat else tree(units)
    heading = f"{record.short_name}: {record.name} ({record.status})"
    if faulty:
        blocks.append([f"Not shown, their files do not fit the unit model: {', '.join(faulty)}"])
    return "\n\n".join(["\n".join(block) for block in [[heading], *blocks]])
