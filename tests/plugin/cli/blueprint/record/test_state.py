import pytest

from blueprint.record.state import RecordState, UnitState, computed
from tests.plugin.cli.blueprint.support import SYSTEM, UNIT

UNDER = ("record", "create", "--under")


def record(cli, under: str, short_name: str, types: list[str]) -> None:
    code, reply = cli(*UNDER, under, stdin={"name": short_name, "short_name": short_name, "types": types})
    assert code == 0, reply


def units(cli, short_name: str, *kinds: str) -> None:
    for number, kind in enumerate(kinds):
        code, reply = cli("unit", "create", short_name, "--kind", kind, stdin=UNIT | {"title": f"{kind} {number}"})
        assert code == 0, reply


def states(cli, short_name: str) -> tuple[str, dict[str, int]]:
    code, reply = cli("record", "show", short_name)
    assert code == 0, reply
    return reply["state"], reply["unit_states"]


def planned(count: int) -> dict[str, int]:
    return {"planned": count, "implemented": 0, "verified": 0}


@pytest.fixture
def tree(repo, cli) -> None:
    # blueprint (system) holds auth (code) and lifecycle (system), which holds cli (code).
    cli("tree", "init", stdin=SYSTEM)
    record(cli, "blueprint", "auth", ["code"])
    record(cli, "blueprint", "lifecycle", ["system"])
    record(cli, "lifecycle", "cli", ["code"])


def test_a_component_counts_its_decisions_and_constraints_and_no_rejected_approach(tree, cli):
    units(cli, "auth", "D", "D", "C", "R")
    assert states(cli, "auth") == ("planned", planned(3))


def test_a_system_counts_the_components_beneath_it_at_any_depth_and_none_of_its_systems_units(tree, cli):
    units(cli, "blueprint", "D", "C")
    units(cli, "lifecycle", "D")
    units(cli, "auth", "D", "C")
    units(cli, "cli", "D", "D", "R")
    assert states(cli, "blueprint") == ("planned", planned(4))
    assert states(cli, "lifecycle") == ("planned", planned(2))


def test_a_system_with_nothing_beneath_it_is_planned(repo, cli):
    cli("tree", "init", stdin=SYSTEM)
    assert states(cli, "blueprint") == ("planned", planned(0))


def test_a_record_beneath_a_system_whose_file_cannot_be_read_is_counted_as_a_component(tree, repo, cli):
    units(cli, "cli", "D")
    units(cli, "lifecycle", "C")
    (repo / "blueprint" / "blueprint" / "lifecycle" / "record.json").write_text("{")
    units(cli, "auth", "D")
    assert states(cli, "blueprint") == ("planned", planned(3))


@pytest.mark.parametrize(
    ("planned_units", "implemented", "verified", "expected"),
    [
        (0, 0, 0, RecordState.PLANNED),
        (3, 0, 0, RecordState.PLANNED),
        (2, 1, 0, RecordState.PARTLY_BUILT),
        (2, 0, 1, RecordState.PARTLY_BUILT),
        (0, 1, 2, RecordState.PARTLY_BUILT),
        (0, 0, 3, RecordState.BUILT),
    ],
)
def test_the_state_follows_the_counts(planned_units, implemented, verified, expected):
    # No command links a unit to code yet (#315), so the rule is tested on its own.
    counts = {UnitState.PLANNED: planned_units, UnitState.IMPLEMENTED: implemented, UnitState.VERIFIED: verified}
    assert computed(counts) is expected


def test_the_text_heading_spells_the_state_out():
    assert RecordState.PARTLY_BUILT.heading == "partly built"
