import pytest

from blueprint.record.model import NewRecord, Status
from tests.plugin.cli.blueprint.support import AUTH


def test_every_failing_field_is_named_at_once_and_nothing_is_written(repo, cli):
    code, reply = cli("record", "create", stdin={"name": "x" * 81, "short_name": "../Auth", "types": []})
    assert code == 1
    assert reply["error"] == "invalid_input"
    for expected in ("name:", "at most 80", "it has 81", "short_name:", "types:"):
        assert expected in reply["message"]
    assert not (repo / "blueprint").exists()


@pytest.mark.parametrize(
    ("new", "named"),
    [
        (AUTH | {"next_number": {"D": 5, "C": 1, "R": 1}}, "next_number"),
        (AUTH | {"schema_version": 1}, "schema_version"),
        (AUTH | {"status": "done"}, "status"),
        (AUTH | {"components": ["cli"]}, "components"),
        (AUTH | {"types": ["system"], "components": ["cli", "cli"]}, "components"),
        (AUTH | {"types": ["system"], "components": ["auth"]}, "components"),
        (AUTH | {"parent": "auth"}, "parent"),
        (AUTH | {"types": ["code", "code"]}, "types"),
        (AUTH | {"name": "   "}, "name"),
        (AUTH | {"name": "Sign\u0000in"}, "name"),
        (AUTH | {"short_name": "a" * 41}, "short_name"),
        ([AUTH], "input"),
    ],
)
def test_a_field_the_caller_may_not_set_or_set_wrongly_is_refused(repo, cli, new, named):
    code, reply = cli("record", "create", stdin=new)
    assert code == 1
    assert reply["error"] == "invalid_input"
    assert f"{named}:" in reply["message"]


def test_only_the_wrong_field_is_reported(repo, cli):
    new = {"name": "x", "short_name": "sys", "types": ["system", "system"], "components": ["cli"]}
    _, reply = cli("record", "create", stdin=new)
    assert "types:" in reply["message"]
    assert "components:" not in reply["message"]


def test_a_system_lists_components_that_have_no_record_yet(repo, cli):
    system = {"name": "Blueprint", "short_name": "blueprint", "types": ["system"], "components": ["cli"]}
    code, reply = cli("record", "create", stdin=system)
    assert code == 0, reply
    assert reply["record"]["components"] == ["cli"]


def test_the_schema_holds_only_the_fields_the_caller_writes(cli):
    code, reply = cli("record", "schema")
    assert code == 0
    fields = reply["schema"]["properties"]
    assert set(fields) == {"name", "short_name", "types", "status", "parent", "components"}
    assert all("description" in field for field in fields.values())
    assert reply["schema"]["properties"]["name"]["maxLength"] == 80


def test_a_field_takes_its_description_from_the_enum():
    status = NewRecord.model_json_schema()["properties"]["status"]
    assert status["description"] == Status.described()
