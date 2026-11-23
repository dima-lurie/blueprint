import pytest

from blueprint.unit.model import UNIT_ID, UNIT_ID_SHAPE


@pytest.mark.parametrize("unit", ["D001", "C042", "R999", "D100", "D1000"])
def test_a_unit_id_is_a_kind_and_a_padded_number(unit):
    assert UNIT_ID.fullmatch(unit)


@pytest.mark.parametrize("unit", ["D000", "D1", "X001", "d001", "D0001", "D\u0660\u0660\u0661", "D001.json"])
def test_any_other_spelling_is_not_a_unit_id(unit):
    assert not UNIT_ID.fullmatch(unit)


def test_the_shape_of_an_id_names_the_kinds_as_a_list():
    assert UNIT_ID_SHAPE.startswith("D, C or R and a number")
