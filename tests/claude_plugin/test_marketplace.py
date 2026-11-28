import json
from pathlib import Path

REPO = Path(__file__).parents[2]
MARKETPLACE = REPO / ".claude-plugin" / "marketplace.json"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_marketplace_lists_the_plugin_from_the_release_branch_of_this_repo():
    marketplace = read_json(MARKETPLACE)
    assert marketplace["name"] == "dima-lurie"
    [entry] = marketplace["plugins"]
    source = entry["source"]
    assert source["source"] == "git-subdir"
    assert source["url"] == "https://github.com/dima-lurie/blueprint.git"
    assert source["ref"] == "release"


def test_the_entry_points_at_the_plugin_and_agrees_with_its_manifest():
    [entry] = read_json(MARKETPLACE)["plugins"]
    manifest = read_json(REPO / entry["source"]["path"] / ".claude-plugin" / "plugin.json")
    assert entry["name"] == manifest["name"]
    assert entry["description"] == manifest["description"]


def test_the_version_has_one_home_in_the_plugin_manifest():
    [entry] = read_json(MARKETPLACE)["plugins"]
    assert "version" not in entry
