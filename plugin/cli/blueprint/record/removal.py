import re
import shutil
from pathlib import Path

from blueprint.cli.reply import ErrorCode, RefusalError
from blueprint.links.model import LINKS_FOLDER
from blueprint.tree import store as tree
from blueprint.tree.store import RECORDS_FOLDER
from blueprint.unit.model import NUMBER_PATTERN


def references_to(short_name: str, folders: list[Path]) -> dict[str, list[str]]:
    # Read as text, not as units: a faulty file still holds a reference, and a links file keeps them as keys.
    pattern = re.compile(rf"(?<![a-z0-9-]){re.escape(short_name)}:{NUMBER_PATTERN}(?![0-9])")
    found: dict[str, list[str]] = {}
    for folder in folders:
        for path in sorted([*folder.glob("*.json"), *(folder / LINKS_FOLDER).glob("*.json")]):
            named = sorted(set(pattern.findall(path.read_text(encoding="utf-8", errors="replace"))))
            if named:
                found[f"{folder.name}/{path.relative_to(folder)}"] = named
    return found


def remove(root: Path, short_name: str) -> Path:
    # The caller holds the lock of the root, as record create does, so no record is created beneath it meanwhile.
    folder = tree.find(root, short_name)
    if folder.parent == root / RECORDS_FOLDER:
        raise RefusalError(
            ErrorCode.NOT_ALLOWED_NOW,
            f"{short_name!r} is the top record of the tree, in {folder}; every other record sits beneath it.",
            "Tell the user that the top record is not removed through Blueprint.",
        )
    inside = tree.records_under(folder)
    if inside:
        raise RefusalError(
            ErrorCode.NOT_ALLOWED_NOW,
            f"The record in {folder} holds other records: {', '.join(found.name for found in inside)}.",
            "Remove each of them first with `blueprint record remove <short_name>`, or move it elsewhere, "
            "so that one call never removes more than one record.",
        )
    others = [found for named in tree.records(root).values() for found in named if found != folder]
    referring = references_to(short_name, others)
    if referring:
        listed = "; ".join(f"{path} names {', '.join(units)}" for path, units in referring.items())
        raise RefusalError(
            ErrorCode.NOT_ALLOWED_NOW,
            f"Other records still refer to units of {short_name!r}: {listed}.",
            "Revise each of those units so it no longer names them, then remove the record. When a unit of it was "
            "replaced, the lesson goes in a rejected approach of the record that replaces it.",
        )
    shutil.rmtree(folder)
    return folder
