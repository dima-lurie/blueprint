import pytest

from blueprint.links.history import Hunk, follow


@pytest.mark.parametrize(
    ("hunks", "expected"),
    [
        ([], (5, 7)),
        ([Hunk(1, 0, 1, 2)], (7, 9)),
        ([Hunk(2, 1, 2, 0)], (4, 6)),
        ([Hunk(9, 1, 9, 3)], (5, 7)),
        ([Hunk(7, 0, 8, 2)], (5, 7)),
        ([Hunk(4, 0, 5, 1)], (6, 8)),
        ([Hunk(5, 0, 6, 1)], (5, 8)),
        ([Hunk(6, 1, 6, 2)], (5, 8)),
        ([Hunk(3, 3, 3, 1)], (3, 5)),
        ([Hunk(7, 3, 7, 1)], (5, 7)),
        ([Hunk(1, 0, 1, 1), Hunk(6, 1, 7, 0), Hunk(20, 1, 20, 1)], (6, 7)),
        ([Hunk(5, 3, 4, 0)], None),
    ],
    ids=[
        "untouched",
        "added above",
        "removed above",
        "edited below",
        "added after the last line",
        "added before the first line",
        "added inside",
        "grown inside",
        "replaced across the first line",
        "replaced across the last line",
        "several hunks",
        "all removed",
    ],
)
def test_a_range_of_lines_5_to_7_is_followed_through_the_hunks(hunks, expected):
    assert follow(5, 7, hunks) == expected
