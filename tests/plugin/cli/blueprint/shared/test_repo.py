import pytest

from tests.plugin.cli.blueprint.support import AUTH, record_file


def test_the_repository_is_found_from_a_folder_inside_it(repo, cli, monkeypatch):
    inside = repo / "src" / "deep"
    inside.mkdir(parents=True)
    monkeypatch.chdir(inside)
    code, _ = cli("record", "create", stdin=AUTH)
    assert code == 0
    assert record_file(repo).is_file()


@pytest.mark.parametrize("argv", [["record", "create"], ["record", "show", "auth"]])
def test_outside_a_git_repository_is_an_environment_error(tmp_path, monkeypatch, cli, argv):
    monkeypatch.chdir(tmp_path)
    code, reply = cli(*argv, stdin=AUTH)
    assert code == 1
    assert reply["error"] == "environment"
    assert not (tmp_path / "blueprint").exists()


def test_a_file_state_blueprint_cannot_use_is_not_reported_as_a_bug(repo, cli):
    (repo / "blueprint").write_text("a file where the records folder goes")
    code, reply = cli("record", "create", stdin=AUTH)
    assert code == 1
    assert reply["error"] == "environment"
    assert str(repo / "blueprint") in reply["message"]


def test_a_created_record_file_can_be_read_like_any_other_file(repo, cli):
    cli("record", "create", stdin=AUTH)
    plain = repo / "plain"
    plain.write_text("")
    assert record_file(repo).stat().st_mode == plain.stat().st_mode
    assert [path.name for path in record_file(repo).parent.iterdir()] == ["record.json"]


def test_a_current_folder_that_was_deleted_is_an_environment_error(tmp_path, monkeypatch, cli):
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    code, reply = cli("record", "show", "auth")
    assert code == 1
    assert reply["error"] == "environment"
