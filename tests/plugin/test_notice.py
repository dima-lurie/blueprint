from pathlib import Path

REPO = Path(__file__).parents[2]


def test_the_installed_plugin_carries_the_repo_notice_unchanged():
    assert (REPO / "plugin" / "NOTICE").read_bytes() == (REPO / "NOTICE").read_bytes()
