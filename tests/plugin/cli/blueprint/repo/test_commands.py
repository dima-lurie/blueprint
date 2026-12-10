import json
import tomllib
from pathlib import Path

import pytest

MANIFEST = Path(__file__).parents[5] / "plugin" / ".claude-plugin" / "plugin.json"
OWN = json.loads(MANIFEST.read_text())["version"]


def test_setup_pins_the_repository_to_the_release_that_runs_it(repo, cli):
    code, reply = cli("repo", "setup")

    assert code == 0, reply
    path = repo / ".blueprint.toml"
    assert reply["file"] == str(path)
    assert reply["version"] == OWN
    assert reply["written"] is True
    assert tomllib.loads(path.read_text()) == {"blueprint": {"version": OWN}}


def test_setup_from_a_folder_inside_the_repository_pins_its_root(repo, cli, monkeypatch):
    (repo / "deep" / "er").mkdir(parents=True)
    monkeypatch.chdir(repo / "deep" / "er")

    code, reply = cli("repo", "setup")

    assert code == 0, reply
    assert reply["file"] == str(repo / ".blueprint.toml")


def test_a_repeat_changes_nothing(repo, cli):
    cli("repo", "setup")
    path = repo / ".blueprint.toml"
    path.write_text(path.read_text() + "# the user's own note\n")
    before = path.read_text()

    code, reply = cli("repo", "setup")

    assert code == 0, reply
    assert reply["written"] is False
    assert path.read_text() == before
    assert sorted(p.name for p in repo.iterdir()) == [".blueprint.toml", ".git"]


def test_a_pin_to_another_release_is_a_conflict_and_is_kept(repo, cli):
    path = repo / ".blueprint.toml"
    path.write_text('[blueprint]\nversion = "0.0.1"\n')

    code, reply = cli("repo", "setup")

    assert code == 1
    assert reply["error"] == "conflict"
    assert "pins Blueprint 0.0.1" in reply["message"]
    assert f'version = "{OWN}"' in reply["hint"]
    assert path.read_text() == '[blueprint]\nversion = "0.0.1"\n'


@pytest.mark.parametrize(
    "text",
    [
        "not toml [",
        '[blueprint]\nversion = "1.2"\n',
        "[blueprint]\nversion = 1\n",
        '[blueprint]\nversion = "1.2.3"\nextra = true\n',
        '[other]\nversion = "1.2.3"\n',
    ],
)
def test_a_pin_file_that_cannot_be_read_is_an_environment_error(repo, cli, text):
    (repo / ".blueprint.toml").write_text(text)

    code, reply = cli("repo", "setup")

    assert code == 1
    assert reply["error"] == "environment"
    assert "[blueprint] table" in reply["hint"]


def test_outside_a_git_repository_nothing_is_written(tmp_path, cli, monkeypatch):
    monkeypatch.chdir(tmp_path)

    code, reply = cli("repo", "setup")

    assert code == 1
    assert reply["error"] == "environment"
    assert list(tmp_path.iterdir()) == []


def test_unexpected_arguments_are_invalid_input(repo, cli):
    code, reply = cli("repo", "setup", "extra")

    assert code == 1
    assert reply["error"] == "invalid_input"
    assert not (repo / ".blueprint.toml").exists()
