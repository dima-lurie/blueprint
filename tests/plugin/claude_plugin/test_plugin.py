import json
from pathlib import Path

MANIFEST = Path(__file__).parents[3] / "plugin" / ".claude-plugin" / "plugin.json"


def test_the_manifest_names_the_license():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["license"] == "Apache-2.0"
