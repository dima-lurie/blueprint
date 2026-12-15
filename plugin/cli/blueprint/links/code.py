import hashlib
import os
import subprocess
from pathlib import Path

from blueprint.cli.reply import ErrorCode, RefusalError
from blueprint.links.model import NewPlace, Place

FINGERPRINT_LENGTH = 16


def tracked(root: Path, files: list[str]) -> set[str]:
    # The files git holds, of those named. Literal, so a * or a ? in a name is that character and not a pattern; a
    # folder is not among them, as git lists only the files beneath it.
    result = subprocess.run(
        ["git", "--literal-pathspecs", "ls-files", "-z", "--full-name", "--", *files],
        cwd=root,
        capture_output=True,
        env=os.environ | {"LC_ALL": "C"},
        check=False,
    )
    if result.returncode != 0:
        raise RefusalError(
            ErrorCode.ENVIRONMENT,
            f"git could not tell which files it holds: {result.stderr.decode(errors='replace').strip()}",
            "Run the command in a git repository, where git works.",
        )
    return set(result.stdout.decode(errors="replace").split("\0")) - {""}


def fingerprint(lines: list[bytes]) -> str:
    # SHA-256 over the lines with LF endings, cut to its first 16 hex characters (links:D017).
    return hashlib.sha256(b"".join(line + b"\n" for line in lines)).hexdigest()[:FINGERPRINT_LENGTH]


def problem(root: Path, place: NewPlace, held: set[str]) -> str | None:
    # What makes the place no real code (links:D011), or None when it is.
    if place.file not in held:
        return f"{place.file} is not a file git holds"
    path = root / place.file
    if path.is_symlink() or not path.is_file():
        return f"{place.file} is not a file in the working tree"
    lines = path.read_bytes().splitlines()
    if place.end > len(lines):
        return f"{place.file} has {len(lines)} lines, so lines {place.start} to {place.end} are not all in it"
    if not any(line.strip() for line in lines[place.start - 1 : place.end]):
        return f"{place.file} lines {place.start} to {place.end} are empty"
    return None


def problems(root: Path, kinds: dict[str, list[NewPlace]]) -> list[str]:
    held = tracked(root, sorted({place.file for places in kinds.values() for place in places}))
    found = []
    for kind, places in kinds.items():
        for index, place in enumerate(places):
            wrong = problem(root, place, held)
            if wrong is not None:
                found.append(f"{kind}.{index}: {wrong}")
    return found


def taken(root: Path, places: list[NewPlace]) -> list[Place]:
    # Called once every place passed its check, so each file is there and has the lines.
    found = []
    for place in places:
        lines = (root / place.file).read_bytes().splitlines()[place.start - 1 : place.end]
        found.append(Place(**place.model_dump(), fingerprint=fingerprint(lines)))
    return found
