import json
import shutil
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


def revised(repo: Path, unit: str) -> None:
    # Until the revision rule is built (unit-id:D004), `unit revise` keeps the id: a newer one is written here.
    path = unit_file(repo, unit)
    path.write_text(json.dumps(json.loads(path.read_text()) | {"id": f"{unit}.02"}))


def test_nothing_changed_reports_no_stale_unit_and_lists_the_planned_ones_and_the_spread(linked, cli):
    reply = check(cli)
    assert reply["status"] == "ok"
    assert reply["stale"] == []
    assert reply["planned"] == ["auth:D002"]
    assert reply["records"] == {
        "auth": {"state": "partly_built", "unit_states": {"planned": 1, "implemented": 1, "verified": 0}, "stale": 0}
    }


def test_code_edited_only_below_an_anchor_leaves_its_unit_intact(linked, cli):
    edit(linked, "src/login.py", "return True\n", "return True\n\n\nx = 1\n")
    commit(linked, "below")
    assert check(cli)["stale"] == []


def test_an_edited_anchor_makes_its_unit_stale(linked, cli):
    edit(linked, "src/login.py", "return check(user)", "return check(user) and user")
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
        }
    ]
    assert check(cli)["records"]["auth"]["stale"] == 1


def test_whitespace_and_a_final_newline_count_as_a_change(linked, cli):
    edit(linked, "tests/test_login.py", "'ann')\n", "'ann')")
    assert stale(cli)["auth:D001"]["reasons"] == ["proof_changed"]


@pytest.mark.parametrize("text", [None, "import os\n", "import os\n\n\ndef login(user):\n"])
def test_a_deleted_file_or_one_cut_short_loses_the_anchor(linked, cli, text):
    if text is None:
        (linked / "src" / "login.py").unlink()
    else:
        (linked / "src" / "login.py").write_text(text)
    unit = stale(cli)["auth:D001"]
    assert unit["reasons"] == ["anchor_lost"]
    assert unit["places"][0]["state"] == "lost"


def test_a_deleted_test_loses_the_proof(linked, cli):
    (linked / "tests" / "test_login.py").unlink()
    commit(linked, "drop the test")
    assert stale(cli)["auth:D001"]["reasons"] == ["proof_lost"]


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
    unit = stale(cli)["auth:D001"]
    assert unit["reasons"] == ["cited_unit_revised"]
    assert unit["cited"] == [{"unit": "auth:D002", "kept": "D002.01", "now": "D002.02"}]


def test_a_faulty_links_file_makes_the_reply_partial_and_names_its_repair(linked, cli):
    links_file(linked, "D002").write_text("{}")
    reply = check(cli)
    assert reply["status"] == "partial"
    assert set(reply["faulty_links"]) == {"auth:D002"}
    assert reply["faulty_links"]["auth:D002"]["file"] == "blueprint/auth/.links/D002.links.json"
    assert "`blueprint unit link <short_name> --unit <number>` writes it anew" in reply["hint"]
    # Counted as planned, as the record's state counts it.
    assert reply["planned"] == ["auth:D002"]
    assert reply["records"]["auth"]["unit_states"]["planned"] == 1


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
    assert "A unit in `faulty` with repair `by_hand`" in reply["hint"]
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


def test_a_record_whose_file_cannot_be_read_still_has_its_spread(linked, cli):
    (linked / "blueprint" / "auth" / "record.json").write_text("not json")
    assert check(cli)["records"]["auth"]["unit_states"] == {"planned": 1, "implemented": 1, "verified": 0}


def test_two_records_with_one_short_name_are_refused(linked, cli):
    copy = linked / "blueprint" / "auth" / "auth"
    copy.mkdir()
    (copy / "record.json").write_text((linked / "blueprint" / "auth" / "record.json").read_text())
    code, reply = cli("links", "check")
    assert (code, reply["error"]) == (1, "conflict")


def test_an_older_revision_of_the_unit_also_makes_it_stale(linked, cli):
    path = links_file(linked, "D001")
    path.write_text(json.dumps(json.loads(path.read_text()) | {"revision": 3}))
    assert stale(cli)["auth:D001"]["revision"] == {"kept": 3, "now": 1}


def test_a_stale_verified_unit_keeps_its_state(linked, cli):
    path = links_file(linked, "D001")
    path.write_text(json.dumps(json.loads(path.read_text()) | {"state": "verified"}))
    edit(linked, "src/login.py", "return check(user)", "return None")
    assert stale(cli)["auth:D001"]["state"] == "verified"


def test_a_unit_cited_in_another_record_is_found_there_and_one_whose_record_is_gone_counts_as_revised(linked, cli):
    record = linked / "blueprint" / "auth" / "record.json"
    record.write_text(json.dumps(json.loads(record.read_text()) | {"types": ["system", "code"]}))
    for short_name in ("billing", "pay"):
        cli("record", "create", "--under", "auth", stdin=AUTH | {"name": short_name, "short_name": short_name})
    cli("unit", "create", "pay", "--kind", "D", stdin=UNIT)
    cli("unit", "create", "billing", "--kind", "D", stdin=UNIT | {"statement": "As [[pay:D001]] says."})
    assert cli("unit", "link", "billing", "--unit", "D001", stdin=LINK)[0] == 0
    assert check(cli)["stale"] == []
    shutil.rmtree(linked / "blueprint" / "auth" / "pay")
    assert stale(cli)["billing:D001"]["cited"] == [{"unit": "pay:D001", "kept": "D001.01", "now": None}]


@pytest.mark.parametrize(
    ("text", "repair"),
    [("[" * 200000, "by_hand"), (json.dumps({"id": "D009.05", "title": "x", "statement": "x", "why": "x"}), "by_hand")],
)
def test_a_unit_file_that_holds_no_id_of_its_own_is_faulty_and_never_revised(linked, cli, text, repair):
    assert cli("unit", "revise", "auth", "--unit", "D001", stdin=UNIT | {"statement": "As [[D002]] says."})[0] == 0
    assert cli("unit", "link", "auth", "--unit", "D001", stdin=LINK)[0] == 0
    unit_file(linked, "D002").write_text(text)
    unit_file(linked, "D001").write_text(text.replace("D009", "D007"))
    code, reply = cli("links", "check")
    assert (code, reply["status"], reply["stale"]) == (0, "partial", [])
    assert {name: found["repair"] for name, found in reply["faulty"].items()} == {
        "auth:D001": repair,
        "auth:D002": repair,
    }


def test_a_unit_whose_fields_are_wrong_is_faulty_with_revise_as_its_repair(linked, cli):
    path = unit_file(linked, "D002")
    path.write_text(json.dumps(json.loads(path.read_text()) | {"title": ""}))
    reply = check(cli)
    assert reply["faulty"]["auth:D002"]["repair"] == "revise"
    assert "A unit in `faulty` with repair `revise`" in reply["hint"]


def test_a_symlink_in_place_of_an_anchored_file_loses_the_anchor(linked, cli):
    (linked / "src" / "copy.py").write_text(LOGIN)
    (linked / "src" / "login.py").unlink()
    (linked / "src" / "login.py").symlink_to("copy.py")
    assert stale(cli)["auth:D001"]["reasons"] == ["anchor_lost"]


def test_an_extra_argument_is_refused(linked, cli):
    code, reply = cli("links", "check", "auth")
    assert (code, reply["error"]) == (1, "invalid_input")
