from blueprint.record.model import NewRecord, Status
from blueprint.shared.described import DescribedEnum


class Colour(DescribedEnum):
    RED = "red", "Warm."
    BLUE = "blue", "Cold."


def test_a_member_is_its_value_and_carries_its_description():
    assert Colour.RED == "red"
    assert Colour("blue") is Colour.BLUE
    assert Colour.BLUE.about == "Cold."


def test_the_description_of_the_set_names_each_member_with_its_own():
    assert Colour.described() == "red: Warm. blue: Cold."


def test_a_field_takes_its_description_from_the_enum():
    status = NewRecord.model_json_schema()["properties"]["status"]
    assert status["description"] == Status.described()
