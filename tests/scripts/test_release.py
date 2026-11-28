import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

import release
from release import MANIFEST, execute, release_notes

REPO = Path(__file__).parents[2]
ZERO = "0" * 40


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@dataclass
class World:
    tmp: Path
    origin: Path  # GitHub
    dev: Path  # where PRs are squash-merged into main
    runs: int = 0

    def land(self, title: str, version: str | None = None, description: str = "the plugin") -> str:
        if version is not None or description != "the plugin":
            manifest = self.dev / MANIFEST
            data = json.loads(manifest.read_text()) if manifest.exists() else {}
            data |= {"name": "blueprint", "description": description}
            if version is not None:
                data["version"] = version
            manifest.parent.mkdir(parents=True, exist_ok=True)
            manifest.write_text(json.dumps(data, indent=2) + "\n")
        else:
            (self.dev / "work.txt").write_text(title)
        git(self.dev, "add", "-A")
        git(self.dev, "commit", "-q", "-m", title)
        git(self.dev, "push", "-q", "origin", "main")
        return git(self.dev, "rev-parse", "HEAD")

    def checkout(self) -> Path:
        # A fresh clone for each run, as actions/checkout makes one for each workflow run.
        self.runs += 1
        clone = self.tmp / f"run-{self.runs}"
        git(self.tmp, "clone", "-q", str(self.origin), str(clone))
        return clone

    def publish(self, commit: str, before: str) -> dict:
        return execute(["publish", commit, "--before", before], self.checkout())

    def ref(self, name: str) -> str | None:
        out = git(self.origin, "for-each-ref", "--format=%(objectname)", name)
        return out or None

    def tags(self) -> list[str]:
        return git(self.origin, "tag", "--list").split()

    def refuse_pushes_to(self, ref: str) -> None:
        hooks = self.tmp / "origin-hooks"
        hooks.mkdir()
        hook = hooks / "pre-receive"
        hook.write_text(f'#!/bin/sh\nwhile read -r old new ref; do [ "$ref" = {ref} ] && exit 1; done\nexit 0\n')
        hook.chmod(0o755)
        git(self.origin, "config", "core.hooksPath", str(hooks))


@pytest.fixture
def world(tmp_path: Path) -> World:
    origin, dev = tmp_path / "origin.git", tmp_path / "dev"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "clone", "-q", str(origin), str(dev))
    for key, value in (("user.name", "test"), ("user.email", "test@example.com"), ("commit.gpgsign", "false")):
        git(dev, "config", key, value)
    w = World(tmp_path, origin, dev)
    w.land("Add the plugin", version="0.1.0")
    return w


def test_a_first_release_tags_the_commit_creates_release_and_lists_every_title(world):
    world.land("feat(unit): create units (#1)")
    world.land("fix: refuse an empty name (#2)")
    before = world.land("Contract rule C5 (#3)")
    bump = world.land("chore(release): 0.2.0 (#4)", version="0.2.0")

    reply = world.publish(bump, before)

    assert reply["ok"] is True, reply
    assert reply["changed"] is True
    assert reply["tag"] == "blueprint--v0.2.0"
    assert reply["tag_action"] == "created"
    assert reply["branch_action"] == "created"
    assert reply["previous_tag"] is None
    assert reply["title"] == "blueprint 0.2.0"
    assert world.ref("refs/tags/blueprint--v0.2.0") == bump
    assert world.ref("refs/heads/release") == bump
    assert reply["notes"] == (
        "The first release: every change so far.\n\n"
        "## feat\n\n- unit: create units (#1)\n\n"
        "## fix\n\n- refuse an empty name (#2)\n\n"
        "## chore\n\n- release: 0.2.0 (#4)\n\n"
        "## other\n\n- Contract rule C5 (#3)\n- Add the plugin"
    )


def test_the_next_release_lists_the_titles_since_the_previous_tag_and_fast_forwards_release(world):
    first = world.land("chore(release): 0.2.0 (#4)", version="0.2.0")
    assert world.publish(first, ZERO)["ok"]
    world.land("docs: say how to install (#5)")
    before = world.land("feat(cli)!: drop the old reply field (#6)")
    bump = world.land("chore(release): 0.3.0 (#7)", version="0.3.0")

    reply = world.publish(bump, before)

    assert reply["ok"] is True, reply
    assert reply["previous_tag"] == "blueprint--v0.2.0"
    assert reply["branch_action"] == "forwarded"
    assert world.ref("refs/heads/release") == bump
    assert world.ref("refs/tags/blueprint--v0.3.0") == bump
    assert reply["notes"] == (
        "Changes since blueprint--v0.2.0.\n\n"
        "## feat\n\n- **Breaking:** cli: drop the old reply field (#6)\n\n"
        "## docs\n\n- say how to install (#5)\n\n"
        "## chore\n\n- release: 0.3.0 (#7)"
    )


def test_the_notes_put_feat_and_fix_first_then_the_other_types_then_free_text():
    titles = [
        "chore: tidy (#9)",
        "Free text (#8)",
        "test: cover it (#7)",
        "fix(cli): a fix (#6)",
        "ci: a check (#5)",
        "refactor: move it (#4)",
        "docs: a page (#3)",
        "feat: a feature (#2)",
        "Merge pull request #1 from dima-lurie/1-start",
    ]
    notes = release_notes(titles, "blueprint--v0.1.0")
    headings = [line for line in notes.splitlines() if line.startswith("## ")]
    assert headings == ["## feat", "## fix", "## refactor", "## docs", "## test", "## ci", "## chore", "## other"]
    assert notes.endswith("## other\n\n- Free text (#8)\n- Merge pull request #1 from dima-lurie/1-start")


def test_notes_with_no_titles_say_so():
    assert release_notes([], "blueprint--v0.1.0") == "Changes since blueprint--v0.1.0.\n\nNo changes."


def test_a_manifest_change_that_keeps_the_version_releases_nothing(world):
    before = world.land("chore: a release before", version="0.2.0")
    commit = world.land("docs(plugin): a new description (#5)", description="a new description")

    reply = world.publish(commit, before)

    assert reply == {"ok": True, "version": "0.2.0", "changed": False}
    assert world.tags() == []
    assert world.ref("refs/heads/release") is None


def test_a_rerun_for_the_same_version_is_harmless(world):
    before = world.land("feat: a feature (#1)")
    bump = world.land("chore(release): 0.2.0 (#2)", version="0.2.0")
    first = world.publish(bump, before)

    again = world.publish(bump, before)

    assert again["ok"] is True, again
    assert again["tag_action"] == "already_there"
    assert again["branch_action"] == "already_there"
    assert again["notes"] == first["notes"]
    assert world.ref("refs/tags/blueprint--v0.2.0") == bump
    assert world.ref("refs/heads/release") == bump


def test_a_rerun_after_a_later_release_leaves_release_where_it_is(world):
    v2 = world.land("chore(release): 0.2.0 (#2)", version="0.2.0")
    assert world.publish(v2, ZERO)["ok"]
    world.land("fix: a fix (#3)")
    v3 = world.land("chore(release): 0.3.0 (#4)", version="0.3.0")
    assert world.publish(v3, v2)["ok"]
    # The 0.2.0 run lost its tag (deleted by hand) and is rerun now.
    git(world.origin, "tag", "-d", "blueprint--v0.2.0")

    reply = world.publish(v2, ZERO)

    assert reply["ok"] is True, reply
    assert reply["tag_action"] == "created"
    assert reply["branch_action"] == "already_there"
    assert world.ref("refs/heads/release") == v3
    assert world.ref("refs/tags/blueprint--v0.2.0") == v2


def test_a_push_that_created_the_branch_has_no_version_before(world):
    bump = world.land("chore(release): 0.2.0 (#2)", version="0.2.0")
    reply = world.publish(bump, ZERO)
    assert reply["ok"] is True, reply
    assert reply["changed"] is True


def test_a_tag_at_another_commit_is_refused_and_nothing_is_pushed(world):
    old = world.land("feat: a feature (#1)")
    git(world.origin, "tag", "blueprint--v0.2.0", old)
    bump = world.land("chore(release): 0.2.0 (#2)", version="0.2.0")

    reply = world.publish(bump, old)

    assert reply["ok"] is False
    assert reply["error"] == "tag_elsewhere"
    assert "blueprint--v0.2.0" in reply["message"]
    assert "Raise `version`" in reply["hint"]
    assert world.ref("refs/tags/blueprint--v0.2.0") == old
    assert world.ref("refs/heads/release") is None


def test_a_release_branch_that_diverged_from_main_is_refused_and_nothing_is_pushed(world):
    base = world.land("feat: a feature (#1)")
    side = world.checkout()
    git(side, "switch", "-q", "-c", "release", base)
    git(side, "-c", "user.name=t", "-c", "user.email=t@e", "commit", "-q", "--allow-empty", "-m", "not on main")
    git(side, "push", "-q", "origin", "release")
    stray = git(side, "rev-parse", "HEAD")
    bump = world.land("chore(release): 0.2.0 (#2)", version="0.2.0")

    reply = world.publish(bump, base)

    assert reply["ok"] is False
    assert reply["error"] == "not_fast_forward"
    assert reply["hint"]
    assert world.ref("refs/heads/release") == stray
    assert world.tags() == []


def test_a_version_that_goes_down_is_refused(world):
    v2 = world.land("chore(release): 0.2.0 (#2)", version="0.2.0")
    down = world.land("chore: lower it (#3)", version="0.1.9")

    reply = world.publish(down, v2)

    assert reply["ok"] is False
    assert reply["error"] == "version_down"
    assert "0.2.0" in reply["hint"]
    assert world.tags() == []


@pytest.mark.parametrize("version", ["0.2", "v0.2.0", "0.2.0-rc.1", "01.2.0", ""])
def test_a_version_that_is_not_major_minor_patch_is_refused(world, version):
    before = world.land("feat: a feature (#1)")
    bump = world.land("chore(release): x (#2)", version=version)

    reply = world.publish(bump, before)

    assert reply["ok"] is False
    assert reply["error"] == "bad_version"
    assert "0.2.0" in reply["hint"]
    assert world.tags() == []


def test_a_refused_push_writes_neither_the_tag_nor_the_branch(world):
    before = world.land("feat: a feature (#1)")
    bump = world.land("chore(release): 0.2.0 (#2)", version="0.2.0")
    world.refuse_pushes_to("refs/heads/release")

    reply = world.publish(bump, before)

    assert reply["ok"] is False
    assert reply["error"] == "command_failed"
    assert "git push" in reply["message"]
    assert "harmless" in reply["hint"]
    assert world.tags() == []
    assert world.ref("refs/heads/release") is None


def test_a_commit_the_repository_does_not_have_is_refused(world):
    head = world.land("feat: a feature (#1)")
    reply = world.publish("f" * 40, head)
    assert reply["error"] == "usage"
    assert "not a commit" in reply["message"]


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["publish"],
        ["publish", "a" * 40],
        ["publish", "a" * 40, "--before"],
        ["publish", "HEAD", "--before", "a" * 40],
        ["publish", "a" * 40, "--before", "HEAD~1"],
        ["publish", "a" * 40, f"--before={'a' * 40}"],
        ["publish", "a" * 40, "--before", "a" * 40, "extra"],
        ["publish", "--before", "a" * 40, "a" * 40],
        ["notes", "a" * 40],
    ],
)
def test_other_arguments_are_refused(tmp_path, argv):
    reply = execute(argv, tmp_path)
    assert reply["error"] == "usage"
    assert "release.py publish <commit> --before <sha>" in reply["hint"]


def test_a_crash_is_reported_as_internal(world, monkeypatch):
    def crash(*_: object) -> None:
        raise ValueError

    monkeypatch.setattr(release, "publish", crash)
    reply = world.publish("a" * 40, ZERO)
    assert reply["ok"] is False
    assert reply["error"] == "internal"
    assert reply["hint"]


def test_the_script_runs_as_a_file_as_the_workflow_runs_it(world):
    before = world.land("feat: a feature (#1)")
    bump = world.land("chore(release): 0.2.0 (#2)", version="0.2.0")
    argv = [sys.executable, str(REPO / "scripts" / "release.py"), "publish", bump, "--before", before]

    proc = subprocess.run(argv, cwd=world.checkout(), capture_output=True, text=True, check=False)

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert json.loads(proc.stdout)["tag"] == "blueprint--v0.2.0"
