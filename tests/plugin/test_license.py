from pathlib import Path

REPO = Path(__file__).parents[2]


def test_the_installed_plugin_carries_the_repo_license_unchanged():
    assert (REPO / "plugin" / "LICENSE").read_bytes() == (REPO / "LICENSE").read_bytes()
