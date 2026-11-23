import pytest

from tests.plugin.cli.blueprint.support import AUTH


@pytest.mark.parametrize(
    "argv",
    [
        ["record", "show"],
        ["record", "show", "auth", "D001"],
        ["record", "show", "", "auth"],
        ["record", "show", "auth", "--unit"],
        ["record", "show", "auth", "--unit", "--unit"],
        ["record", "show", "auth", "--unit=D001"],
        ["record", "show", "auth", "-u", "D001"],
        ["record", "show", "auth", "--uni", "D001"],
        ["record", "create", "auth"],
        ["record", "schema", "auth"],
    ],
)
def test_arguments_have_one_spelling(repo, cli, argv):
    cli("record", "create", stdin=AUTH)
    code, reply = cli(*argv, stdin=AUTH)
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert "Run it as: blueprint record" in reply["hint"]
