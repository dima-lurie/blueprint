import json
from pathlib import Path

REPO = Path(__file__).parents[2]
PLUGIN = REPO / "plugin"


def test_the_installed_plugin_carries_the_repo_license_unchanged():
    assert (PLUGIN / "LICENSE").read_bytes() == (REPO / "LICENSE").read_bytes()


def test_the_manifest_names_the_license():
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["license"] == "Apache-2.0"
