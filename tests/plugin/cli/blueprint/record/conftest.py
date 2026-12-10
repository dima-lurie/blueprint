import pytest

from blueprint.record.state import RecordState


@pytest.fixture
def built(monkeypatch) -> None:
    # No command links a unit to code yet (#317), so a record is built only by setting what its state comes to.
    monkeypatch.setattr("blueprint.record.state.computed", lambda counts: RecordState.BUILT)
