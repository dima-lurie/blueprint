from pathlib import Path

from blueprint.unit.model import UNIT_ID


def unit_ids(folder: Path) -> list[str]:
    ids = [path.stem for path in folder.glob("*.json") if UNIT_ID.fullmatch(path.stem) and path.is_file()]
    return sorted(ids, key=lambda unit: (unit[0], int(unit[1:])))
