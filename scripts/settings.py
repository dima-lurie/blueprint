"""The repo's settings, in .tend.toml at its root (agent-contracts/env.md E2).

The file has the shape pyproject.toml has: [repo] holds the facts several pieces of the tooling read, and each piece
owns a table of its own. The core finds the file, reads it, refuses a table no piece owns, and hands each piece its
table, which the piece checks, refusing a key it does not know.

    [repo]
    owner = "dima-lurie"   # the account the GitHub Project belongs to
    project = 3            # the number of that Project
"""

import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FILE = ".tend.toml"
ERROR = "bad_settings"


class SettingsError(Exception):
    def __init__(self, *, message: str, hint: str, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.field = field

    def envelope(self) -> dict[str, Any]:
        reply: dict[str, Any] = {"ok": False, "error": ERROR, "message": self.message, "hint": self.hint}
        if self.field is not None:
            reply["field"] = self.field
        return reply


@dataclass(frozen=True)
class RepoSettings:
    owner: str
    project: int


@dataclass(frozen=True)
class Settings:
    repo: RepoSettings


def check_keys(table: str, values: dict[str, Any], known: set[str]) -> None:
    for key in values:
        if key not in known:
            raise SettingsError(
                message=f"{FILE} has the key {key!r} in [{table}], which tend does not know.",
                hint=f"Remove it, or correct its name: [{table}] takes {', '.join(sorted(known))}.",
                field=f"{table}.{key}",
            )
    if missing := sorted(known - values.keys()):
        raise SettingsError(
            message=f"{FILE} has no {missing[0]!r} in [{table}].",
            hint=f"Add it to [{table}].",
            field=f"{table}.{missing[0]}",
        )


def parse_repo(values: dict[str, Any]) -> RepoSettings:
    check_keys("repo", values, {"owner", "project"})
    owner, project = values["owner"], values["project"]
    if not isinstance(owner, str) or not owner:
        raise SettingsError(
            message=f"repo.owner in {FILE} must be a non-empty string.",
            hint='Write the account the GitHub Project belongs to, for example owner = "octocat".',
            field="repo.owner",
        )
    # A TOML boolean is a Python bool, which is an int too.
    if not isinstance(project, int) or isinstance(project, bool) or project < 1:
        raise SettingsError(
            message=f"repo.project in {FILE} must be a whole number of 1 or more.",
            hint="Write the number of the GitHub Project, as its URL shows it, for example project = 3.",
            field="repo.project",
        )
    return RepoSettings(owner, project)


# Each table of the file, and the piece's parser that checks it.
TABLES: dict[str, Callable[[dict[str, Any]], Any]] = {"repo": parse_repo}


def find(cwd: Path) -> Path:
    for folder in [cwd, *cwd.parents]:
        if (folder / FILE).is_file():
            return folder / FILE
    raise SettingsError(
        message=f"No {FILE} in {cwd} or any folder above it.",
        hint=f"Run the command inside a repo that has {FILE} at its root.",
    )


def load(cwd: Path) -> Settings:
    path = find(cwd.resolve())
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise SettingsError(
            message=f"{path} is not valid TOML: {e}.", hint="Correct the file, then run the command again."
        ) from e
    for name, value in data.items():
        if name not in TABLES or not isinstance(value, dict):
            raise SettingsError(
                message=f"{path} has {name!r} at the top, which is not a table tend knows.",
                hint=f"Put the settings in its tables: {', '.join(f'[{t}]' for t in TABLES)}.",
                field=name,
            )
    if "repo" not in data:
        raise SettingsError(
            message=f"{path} has no [repo] table.", hint="Add [repo] with owner and project.", field="repo"
        )
    return Settings(repo=parse_repo(data["repo"]))
