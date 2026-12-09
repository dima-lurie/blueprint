from pathlib import Path

import pytest

import settings
from settings import RepoSettings, Settings, SettingsError, load

GOOD = '[repo]\nowner = "octocat"\nproject = 7\n'


def write(folder: Path, text: str) -> Path:
    (folder / ".tend.toml").write_text(text)
    return folder


def refusal(folder: Path) -> SettingsError:
    with pytest.raises(SettingsError) as e:
        load(folder)
    return e.value


def test_the_repo_table_is_read(tmp_path: Path) -> None:
    assert load(write(tmp_path, GOOD)) == Settings(repo=RepoSettings("octocat", 7))


def test_the_file_is_found_from_a_folder_below_it(tmp_path: Path) -> None:
    below = write(tmp_path, GOOD) / "a" / "b"
    below.mkdir(parents=True)

    assert load(below).repo == RepoSettings("octocat", 7)


def test_the_nearest_file_wins(tmp_path: Path) -> None:
    write(tmp_path, '[repo]\nowner = "outer"\nproject = 1\n')
    inner = tmp_path / "inner"
    inner.mkdir()
    write(inner, GOOD)

    assert load(inner).repo.owner == "octocat"


def test_no_file_is_refused(tmp_path: Path) -> None:
    e = refusal(tmp_path)

    assert ".tend.toml" in e.message
    assert e.field is None


def test_a_file_that_is_not_toml_is_refused(tmp_path: Path) -> None:
    e = refusal(write(tmp_path, "[repo\n"))

    assert "not valid TOML" in e.message
    assert e.field is None


@pytest.mark.parametrize(
    ("text", "field"),
    [
        (GOOD + "[tool]\nx = 1\n", "tool"),  # a table no piece owns
        ('owner = "octocat"\n' + GOOD, "owner"),  # a key at the top, outside any table
        ("", "repo"),
        ('[repo]\nowner = "octocat"\n', "repo.project"),
        ("[repo]\nproject = 7\n", "repo.owner"),
        (GOOD + "board = 3\n", "repo.board"),  # a key [repo] does not know
        ('[repo]\nowner = ""\nproject = 7\n', "repo.owner"),
        ("[repo]\nowner = 3\nproject = 7\n", "repo.owner"),
        ('[repo]\nowner = "octocat"\nproject = "7"\n', "repo.project"),
        ('[repo]\nowner = "octocat"\nproject = 0\n', "repo.project"),
        ('[repo]\nowner = "octocat"\nproject = true\n', "repo.project"),
    ],
)
def test_a_bad_setting_is_refused_naming_its_key(tmp_path: Path, text: str, field: str) -> None:
    e = refusal(write(tmp_path, text))

    assert e.field == field
    assert e.hint


def test_the_refusal_is_an_envelope_with_the_key() -> None:
    e = SettingsError(message="bad", hint="fix it", field="repo.owner")

    assert e.envelope() == {
        "ok": False,
        "error": settings.ERROR,
        "message": "bad",
        "hint": "fix it",
        "field": "repo.owner",
    }
    assert "field" not in SettingsError(message="bad", hint="fix it").envelope()


def test_the_repos_own_file_is_valid() -> None:
    assert load(Path(__file__).parents[2]).repo.project >= 1
