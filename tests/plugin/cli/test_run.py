from pathlib import Path
import tomllib

CLI = Path(__file__).parents[3] / "plugin" / "cli"
REPO = CLI.parents[1]


def locked_versions(lock: Path) -> dict[str, str]:
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["package"]
    return {p["name"]: p["version"] for p in packages if "version" in p}


def test_the_tests_run_against_the_dependency_versions_the_plugin_ships():
    shipped = locked_versions(CLI / "run.py.lock")
    tested = locked_versions(REPO / "uv.lock")
    assert "pydantic" in shipped
    assert shipped.items() <= tested.items()
