import json
import subprocess
from pathlib import Path

import pytest

from tests.plugin.cli.blueprint.support import AUTH, UNIT, links_file, unit_file

GIT = ["git", "-c", "user.name=T", "-c", "user.email=t@example.com"]
LOGIN = "import os\n\n\ndef login(user):\n    return check(user)\n\n\ndef check(user):\n    return True\n"
TEST = "def test_login():\n    assert login('ann')\n"
LINK = {
    "anchors": [{"file": "src/login.py", "start": 4, "end": 5, "name": "login"}],
    "proofs": [{"file": "tests/test_login.py", "start": 1, "end": 2}],
}


def git(repo: Path, *args: str) -> str:
    return subprocess.run([*GIT, *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def linked(repo, cli) -> Path:
    # auth with D001 linked to login and its test, D002 planned, and R001; all committed.
    git(repo, "init", "-q")
    cli("tree", "init", stdin=AUTH)
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | {"title": "Hash them"})
    cli("unit", "create", "auth", "--kind", "R", stdin=UNIT | {"title": "Plain text"})
    (repo / "src").mkdir()
    (repo / "src" / "login.py").write_text(LOGIN)
    (repo / "tests").mkdir()
    (repo / "tests" / "test_login.py").write_text(TEST)
    commit(repo, "code")
    code, reply = cli("unit", "link", "auth", "--unit", "D001", stdin=LINK)
    assert code == 0, reply
    commit(repo, "link")
    return repo


def check(cli) -> dict:
    code, reply = cli("links", "check")
    assert code == 0, reply
    return reply


def stale(cli) -> dict[str, dict]:
    return {unit["unit"]: unit for unit in check(cli)["stale"]}


def edit(repo: Path, path: str, old: str, new: str) -> None:
    file = repo / path
    file.write_text(file.read_text().replace(old, new, 1))


def test_nothing_changed_reports_no_stale_unit_and_lists_the_planned_ones_and_the_spread(linked, cli):
    reply = check(cli)
    assert reply["status"] == "ok"
    assert reply["stale"] == []
    assert reply["planned"] == ["auth:D002"]
    assert reply["records"] == {
        "auth": {"state": "partly_built", "unit_states": {"planned": 1, "implemented": 1, "verified": 0}, "stale": 0}
    }


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("import os\n", "import os\nimport sys\n\n"),
        ("import os\n\n", ""),
        ("return True\n", "return True\n\n\nx = 1\n"),
    ],
)
def test_code_edited_only_above_or_below_an_anchor_leaves_its_unit_intact(linked, cli, old, new):
    edit(linked, "src/login.py", old, new)
    commit(linked, "elsewhere")
    assert check(cli)["stale"] == []


def test_an_edited_anchor_makes_its_unit_stale_and_names_the_commit_that_did_it(linked, cli):
    edit(linked, "src/login.py", "import os\n", "import os\nimport re\n")
    commit(linked, "shift")
    edit(linked, "src/login.py", "return check(user)", "return check(user) and user")
    made = commit(linked, "change login")
    commit(linked, "later")
    unit = stale(cli)["auth:D001"]
    assert unit["state"] == "implemented"
    assert unit["reasons"] == ["anchor_changed"]
    assert unit["places"] == [
        {
            "kind": "anchor",
            "file": "src/login.py",
            "start": 4,
            "end": 5,
            "name": "login",
            "state": "changed",
            "now": {"file": "src/login.py", "start": 5, "end": 6},
        }
    ]
    assert unit["since"] == {"commit": made, "subject": "change login"}
    assert check(cli)["records"]["auth"]["stale"] == 1


def test_a_change_not_committed_yet_is_named_as_none(linked, cli):
    edit(linked, "tests/test_login.py", "'ann'", "'bob'")
    unit = stale(cli)["auth:D001"]
    assert unit["reasons"] == ["proof_changed"]
    assert unit["since"] is None


def test_whitespace_and_a_final_newline_count_as_a_change(linked, cli):
    edit(linked, "tests/test_login.py", "'ann')\n", "'ann')")
    assert stale(cli)["auth:D001"]["reasons"] == ["proof_changed"]


def test_a_renamed_file_moves_its_anchor_and_the_unit_stays_intact(linked, cli):
    git(linked, "mv", "src/login.py", "src/signin.py")
    commit(linked, "rename")
    assert check(cli)["stale"] == []


def test_a_renamed_and_shifted_anchor_is_followed(linked, cli):
    git(linked, "mv", "src/login.py", "src/signin.py")
    edit(linked, "src/signin.py", "import os\n", "import os\nimport re\n")
    commit(linked, "rename and shift")
    assert check(cli)["stale"] == []
    edit(linked, "src/signin.py", "return check(user)", "return None")
    unit = stale(cli)["auth:D001"]
    assert unit["reasons"] == ["anchor_changed"]
    assert unit["places"][0]["now"] == {"file": "src/signin.py", "start": 5, "end": 6}


@pytest.mark.parametrize(
    "remove",
    [
        lambda repo: (repo / "src" / "login.py").unlink(),
        lambda repo: edit(repo, "src/login.py", "def login(user):\n    return check(user)\n", ""),
    ],
)
def test_a_deleted_file_or_removed_lines_lose_the_anchor(linked, cli, remove):
    remove(linked)
    unit = stale(cli)["auth:D001"]
    assert unit["reasons"] == ["anchor_lost"]
    assert unit["places"][0]["state"] == "lost"
    assert unit["places"][0]["now"] is None


def test_a_deleted_test_loses_the_proof(linked, cli):
    (linked / "tests" / "test_login.py").unlink()
    commit(linked, "drop the test")
    assert stale(cli)["auth:D001"]["reasons"] == ["proof_lost"]


def revised(repo: Path, unit: str) -> None:
    # Until the revision rule is built (unit-id:D004), `unit revise` keeps the id: a newer one is written here.
    path = unit_file(repo, unit)
    path.write_text(json.dumps(json.loads(path.read_text()) | {"id": f"{unit}.02"}))


def test_a_newer_revision_of_the_unit_makes_it_stale(linked, cli):
    revised(linked, "D001")
    unit = stale(cli)["auth:D001"]
    assert unit["reasons"] == ["unit_revised"]
    assert unit["revision"] == {"kept": 1, "now": 2}


def test_a_newer_revision_of_a_cited_unit_makes_it_stale(linked, cli):
    cites = UNIT | {"statement": "As [[D002]] says."}
    assert cli("unit", "revise", "auth", "--unit", "D001", stdin=cites)[0] == 0
    assert cli("unit", "link", "auth", "--unit", "D001", stdin=LINK)[0] == 0
    commit(linked, "cite D002")
    assert check(cli)["stale"] == []
    revised(linked, "D002")
    made = commit(linked, "revise D002")
    unit = stale(cli)["auth:D001"]
    assert unit["reasons"] == ["cited_unit_revised"]
    assert unit["cited"] == [{"unit": "auth:D002", "kept": "D002.01", "now": "D002.02"}]
    assert unit["since"]["commit"] == made


def test_a_links_file_not_committed_is_checked_against_the_working_tree(linked, cli):
    assert cli("unit", "link", "auth", "--unit", "D002", stdin=LINK)[0] == 0
    assert "auth:D002" not in stale(cli)
    edit(linked, "src/login.py", "return check(user)", "return None")
    found = stale(cli)
    assert found["auth:D002"]["since"] is None
    assert found["auth:D001"]["since"] is None


def test_code_changed_after_linking_in_the_commit_that_holds_the_links_file_names_that_commit(linked, cli):
    assert cli("unit", "link", "auth", "--unit", "D002", stdin=LINK)[0] == 0
    edit(linked, "src/login.py", "return check(user)", "return None")
    made = commit(linked, "link and change")
    assert stale(cli)["auth:D002"]["since"]["commit"] == made


def test_a_links_file_committed_before_the_code_it_was_linked_against_reads_as_stale(linked, cli):
    # A known limit (links:C002): git cannot tell which code a link was made against, only when its file was written.
    edit(linked, "src/login.py", "import os\n", "import os\nimport re\n")
    shifted = LINK | {"anchors": [{"file": "src/login.py", "start": 5, "end": 6}]}
    assert cli("unit", "link", "auth", "--unit", "D002", stdin=shifted)[0] == 0
    git(linked, "add", "blueprint")
    git(linked, "commit", "-q", "-m", "records first")
    commit(linked, "code second")
    assert stale(cli)["auth:D002"]["reasons"] == ["anchor_changed"]


def test_a_faulty_links_file_makes_the_reply_partial_and_names_its_repair(linked, cli):
    links_file(linked, "D002").write_text("{}")
    reply = check(cli)
    assert reply["status"] == "partial"
    assert set(reply["faulty_links"]) == {"auth:D002"}
    assert reply["faulty_links"]["auth:D002"]["file"] == "blueprint/auth/.links/D002.links.json"
    assert "`blueprint unit link auth --unit D002` writes it anew" in reply["hint"]
    assert reply["planned"] == []


def test_a_systems_spread_comes_from_its_components(linked, cli):
    record = linked / "blueprint" / "auth" / "record.json"
    record.write_text(json.dumps(json.loads(record.read_text()) | {"types": ["system", "code"]}))
    cli("record", "create", "--under", "auth", stdin=AUTH | {"name": "Billing", "short_name": "billing"})
    cli("unit", "create", "billing", "--kind", "D", stdin=UNIT)
    assert cli("unit", "link", "billing", "--unit", "D001", stdin=LINK)[0] == 0
    edit(linked, "src/login.py", "return check(user)", "return None")
    reply = check(cli)
    assert [unit["unit"] for unit in reply["stale"]] == ["billing:D001"]
    assert reply["records"]["auth"]["stale"] == 1
    assert reply["records"]["auth"]["unit_states"] == {"planned": 0, "implemented": 1, "verified": 0}


def test_a_unit_file_that_cannot_be_read_makes_the_reply_partial_and_is_still_checked(linked, cli):
    unit_file(linked, "D001").write_text("not json")
    edit(linked, "src/login.py", "return check(user)", "return None")
    reply = check(cli)
    assert reply["status"] == "partial"
    assert reply["faulty"]["auth:D001"]["file"] == "blueprint/auth/D001.json"
    assert reply["faulty"]["auth:D001"]["repair"] == "by_hand"
    assert "auth:D001" in reply["hint"]
    assert [unit["reasons"] for unit in reply["stale"]] == [["anchor_changed"]]


def test_a_cited_unit_that_cannot_be_read_is_reported_as_faulty_and_not_as_revised(linked, cli):
    cites = UNIT | {"statement": "As [[D002]] and [[D003]] say."}
    assert cli("unit", "create", "auth", "--kind", "D", stdin=UNIT | {"title": "Salt them"})[0] == 0
    assert cli("unit", "revise", "auth", "--unit", "D001", stdin=cites)[0] == 0
    assert cli("unit", "link", "auth", "--unit", "D001", stdin=LINK)[0] == 0
    commit(linked, "cite D002 and D003")
    unit_file(linked, "D002").write_text("not json")
    reply = check(cli)
    assert (reply["status"], reply["stale"]) == ("partial", [])
    assert set(reply["faulty"]) == {"auth:D002"}
    revised(linked, "D003")
    assert stale(cli)["auth:D001"]["cited"] == [{"unit": "auth:D003", "kept": "D003.01", "now": "D003.02"}]


def test_a_cited_unit_that_is_gone_counts_as_revised(linked, cli):
    assert cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT | {"statement": "As [[D002]] says."})[0] == 0
    assert cli("unit", "link", "auth", "--unit", "D001", stdin=LINK)[0] == 0
    commit(linked, "cite D002")
    unit_file(linked, "D002").unlink()
    assert stale(cli)["auth:D001"]["cited"] == [{"unit": "auth:D002", "kept": "D002.01", "now": None}]


def test_a_unit_stale_again_after_being_mended_names_the_latest_commit(linked, cli):
    edit(linked, "src/login.py", "return check(user)", "return None")
    commit(linked, "break the anchor")
    edit(linked, "src/login.py", "return None", "return check(user)")
    commit(linked, "mend the anchor")
    edit(linked, "tests/test_login.py", "'ann'", "'bob'")
    made = commit(linked, "change the proof")
    unit = stale(cli)["auth:D001"]
    assert unit["reasons"] == ["proof_changed"]
    assert unit["since"]["commit"] == made


def test_a_shifted_place_of_a_stale_unit_is_listed_with_its_new_lines(linked, cli):
    edit(linked, "src/login.py", "import os\n", "import os\nimport re\n")
    edit(linked, "tests/test_login.py", "'ann'", "'bob'")
    places = stale(cli)["auth:D001"]["places"]
    assert [(place["kind"], place["state"], place["now"]["start"]) for place in places] == [
        ("anchor", "shifted", 5),
        ("proof", "changed", 1),
    ]


def test_a_moved_place_of_a_stale_unit_is_listed_under_its_new_name(linked, cli):
    git(linked, "mv", "src/login.py", "src/signin.py")
    edit(linked, "tests/test_login.py", "'ann'", "'bob'")
    anchor = stale(cli)["auth:D001"]["places"][0]
    assert (anchor["state"], anchor["now"]) == ("moved", {"file": "src/signin.py", "start": 4, "end": 5})


def test_a_unit_relinked_in_a_merge_has_the_merge_as_its_baseline(linked, cli):
    main = git(linked, "branch", "--show-current")
    git(linked, "checkout", "-q", "-b", "feat")
    edit(linked, "src/login.py", "return check(user)", "return check(user) and user")
    assert cli("unit", "link", "auth", "--unit", "D001", stdin=LINK)[0] == 0
    commit(linked, "feat relinks")
    git(linked, "checkout", "-q", main)
    edit(linked, "src/login.py", "import os\n", "import os\nimport re\nimport sys\n")
    commit(linked, "main adds imports")
    git(linked, "checkout", "-q", "feat")
    git(linked, "merge", "-q", "--no-edit", main)
    shifted = LINK | {"anchors": [{"file": "src/login.py", "start": 6, "end": 7, "name": "login"}]}
    assert cli("unit", "link", "auth", "--unit", "D001", stdin=shifted)[0] == 0
    git(linked, "commit", "-q", "--amend", "--no-edit", "-a")
    assert check(cli)["stale"] == []


def branch(repo: Path) -> str:
    return git(repo, "branch", "--show-current")


def test_a_unit_relinked_on_main_keeps_main_as_its_baseline_when_a_branch_merges_main(linked, cli):
    main = branch(linked)
    git(linked, "checkout", "-q", "-b", "feat")
    edit(linked, "src/login.py", "import os\n", "import os\nimport re\nimport sys\n")
    commit(linked, "feat shifts login")
    git(linked, "checkout", "-q", main)
    assert cli("unit", "link", "auth", "--unit", "D001", stdin=LINK | {"proofs": []})[0] == 0
    commit(linked, "main relinks D001")
    git(linked, "checkout", "-q", "feat")
    git(linked, "merge", "-q", "--no-edit", main)
    assert check(cli)["stale"] == []


def test_code_shifted_on_main_is_followed_when_a_branch_that_linked_merges_main(linked, cli):
    main = branch(linked)
    git(linked, "checkout", "-q", "-b", "feat")
    assert cli("unit", "link", "auth", "--unit", "D002", stdin=LINK)[0] == 0
    commit(linked, "feat links D002")
    git(linked, "checkout", "-q", main)
    edit(linked, "src/login.py", "import os\n", "import os\nimport re\n")
    commit(linked, "main shifts login")
    git(linked, "checkout", "-q", "feat")
    git(linked, "merge", "-q", "--no-edit", main)
    assert check(cli)["stale"] == []


def test_a_file_deleted_and_added_back_shifted_is_followed(linked, cli):
    text = (linked / "src" / "login.py").read_text()
    (linked / "src" / "login.py").unlink()
    commit(linked, "delete")
    (linked / "src" / "login.py").write_text(text.replace("import os\n", "import os\nimport re\n"))
    commit(linked, "add back")
    assert check(cli)["stale"] == []


@pytest.mark.parametrize("variable", ["GIT_GLOB_PATHSPECS", "GIT_ICASE_PATHSPECS", "GIT_NOGLOB_PATHSPECS"])
def test_pathspec_variables_do_not_change_the_answer(linked, cli, monkeypatch, variable):
    monkeypatch.setenv(variable, "1")
    assert check(cli)["stale"] == []


def test_the_users_git_settings_do_not_change_the_answer(linked, cli):
    settings = {
        "diff.algorithm": "patience",
        "diff.indentHeuristic": "false",
        "diff.interHunkContext": "10",
        "diff.renames": "false",
        "diff.noprefix": "true",
        "log.showSignature": "true",
        "core.quotePath": "true",
        "diff.strip.textconv": "grep -v '^#'",
        "i18n.logOutputEncoding": "latin1",
    }
    for key, value in settings.items():
        git(linked, "config", key, value)
    (linked / ".gitattributes").write_text("*.py -diff\n*.py diff=strip\n")
    git(linked, "mv", "src/login.py", "src/signin.py")
    edit(linked, "src/signin.py", "import os\n", "import os\nimport re\n# a\n# b\n")
    edit(linked, "src/signin.py", "return True", "return False")
    commit(linked, "rename, shift and edit below")
    assert check(cli)["stale"] == []
    edit(linked, "src/signin.py", "return check(user)", "return None")
    made = commit(linked, "brisé, naïve")
    assert stale(cli)["auth:D001"]["since"] == {"commit": made, "subject": "brisé, naïve"}


def test_a_file_name_with_pathspec_characters_is_taken_as_it_is(linked, cli):
    (linked / "src" / "[l]ogin.py").write_text(LOGIN)
    (linked / "src" / "logins.py").write_text("x = 1\n")
    commit(linked, "two files")
    sent = {"anchors": [{"file": "src/[l]ogin.py", "start": 4, "end": 5}]}
    assert cli("unit", "link", "auth", "--unit", "D002", stdin=sent)[0] == 0
    commit(linked, "link")
    edit(linked, "src/[l]ogin.py", "import os\n", "import os\nimport re\n")
    edit(linked, "src/login.py", "import os\n", "import os\n\n\n\n")
    commit(linked, "shift both")
    assert "auth:D002" not in stale(cli)


def test_a_record_whose_file_cannot_be_read_still_has_its_spread(linked, cli):
    (linked / "blueprint" / "auth" / "record.json").write_text("not json")
    assert check(cli)["records"]["auth"]["unit_states"] == {"planned": 1, "implemented": 1, "verified": 0}


def test_git_that_cannot_run_in_the_folder_is_refused(repo, cli):
    cli("tree", "init", stdin=AUTH)
    code, reply = cli("links", "check")
    assert (code, reply["error"]) == (1, "environment")
    assert reply["message"].startswith("git rev-parse failed")


def test_two_records_with_one_short_name_are_refused(linked, cli):
    copy = linked / "blueprint" / "auth" / "auth"
    copy.mkdir()
    (copy / "record.json").write_text((linked / "blueprint" / "auth" / "record.json").read_text())
    code, reply = cli("links", "check")
    assert (code, reply["error"]) == (1, "conflict")


def test_a_shallow_clone_is_refused(linked, tmp_path, cli, monkeypatch):
    commit(linked, "second")
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{linked}", str(clone)], check=True)
    monkeypatch.chdir(clone)
    code, reply = cli("links", "check")
    assert (code, reply["error"]) == (1, "environment")
    assert "fetch-depth 0" in reply["hint"]


def test_a_repository_with_no_commit_checks_against_the_working_tree(repo, cli):
    git(repo, "init", "-q")
    cli("tree", "init", stdin=AUTH)
    cli("unit", "create", "auth", "--kind", "D", stdin=UNIT)
    (repo / "a.py").write_text("x = 1\n")
    git(repo, "add", "a.py")
    assert (
        cli("unit", "link", "auth", "--unit", "D001", stdin={"anchors": [{"file": "a.py", "start": 1, "end": 1}]})[0]
        == 0
    )
    (repo / "a.py").write_text("x = 2\n")
    assert stale(cli)["auth:D001"]["since"] is None


def test_an_extra_argument_is_refused(linked, cli):
    code, reply = cli("links", "check", "auth")
    assert (code, reply["error"]) == (1, "invalid_input")
