from tests.plugin.cli.blueprint.support import AUTH


def test_a_folder_named_like_a_unit_is_not_a_unit(repo, cli):
    cli("record", "create", stdin=AUTH)
    (repo / "blueprint" / "auth" / "D001.json").mkdir()
    code, reply = cli("record", "show", "auth")
    assert code == 0, reply
    assert reply["units"] == {}
