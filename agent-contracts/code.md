# Contract: agent ↔ code

Architecture, conventions, how to test, and what "done" means. Each rule: claim, why, and how it is enforced.

## C1. The plugin is the `plugin/` folder; everything else is repo tooling

- `plugin/` is what a user installs: `.claude-plugin/` (`plugin.json`, and `icon.png`, the icon Claude Code's plugin directory takes), `LICENSE` and `NOTICE` (copies of the repo's), `bin/blueprint` (a launcher that runs the CLI with `uv`), `cli/` (the Python program: `run.py` and the `blueprint` package, with `pyproject.toml` and `uv.lock`, which make it a uv project), `hooks/` (`hooks.json` and the scripts it runs, which need only the shell and POSIX tools, not `uv`), and later `skills/`. The plugin's version has one home, `plugin.json`; the release PR is the only change to it (E8), and the marketplace entry sets none.
- Inside the `blueprint` package, `cli/` is the command-line layer (dispatch, arguments, standard input, the reply, crash reports, the command type, the command index). Each noun is a package holding its model, store and commands, as far as it has them, and beside them the other modules its commands are built from; another noun's package may import them. `topics/` is not a noun: it holds the closed list of topics, the types and the sections each type requires, which the record, the unit and the outline read. `shared/` holds what several packages use: `repo.py`, what a command needs from the repository; `described.py`, an enum whose members carry their descriptions; and `faults.py`, which builds a partial reply from the faulty files a command found (C2). A constant lives in the module that owns it; there is no shared config module.
- `.claude-plugin/marketplace.json` at the repo root is the marketplace users add: it lists the plugin from the folder `plugin` on the branch `release`, and is not part of the plugin. `scripts/`, `tests/`, `notes/` and `agent-contracts/` never ship, and nothing in `plugin/` imports from them.
- The CLI's dependencies are listed in `plugin/cli/pyproject.toml` and pinned in `plugin/cli/uv.lock`. pydantic is the only one; another needs the user's approval. The dev tools pin the same versions, so the tests run against what ships. The launcher keeps the CLI's environment in the user's cache, never in the plugin's folder. Dependabot updates both locks in one PR.
- **Why:** an installed copy carries the plugin and nothing else, and a dependency is fetched on the user's machine on first run, so each one is a cost every user pays; and Claude Code manages the installed plugin's folder, which may be read-only.
- **Enforced by:** a test compares `plugin/cli/uv.lock` with `uv.lock`; a test runs a read-only copy of the plugin and checks that nothing is written into it; and tests compare `plugin/LICENSE` and `plugin/NOTICE` with the root copies. The rest — nothing (judgement).

## C2. Every reply of the CLI is one JSON object in the envelope

- A reply's first name is `status`: `ok`, `partial` or `failed`. Every reply has `next`; a failure adds `error`, `message` and `hint`; a partial reply adds `hint` to the command's fields. The error codes are the fixed list in `reply.ErrorCode`. The exit status is 0 for `ok` and `partial` and 1 for `failed`.
- A reply is `partial` when, after the command, a unit file or `outline.json` it was computed from still cannot be used as written. It names each such file in `faulty` or `faulty_outline`, and its hint says how each is repaired; an `ok` reply names none. On a write, `partial` means written: a write that did not happen is always `failed`. What `record validate` finds is its answer, in an `ok` reply.
- A command returns its fields, or `Partial` with its fields and a hint, or raises `RefusalError` with a code, a message and a hint that says what to do instead. It never prints and never exits.
- A crash becomes `internal`: no traceback is printed, and the details go to a file the hint names.
- When the program stops without a reply (uv cannot fetch a dependency, the process is killed), the launcher answers `environment` in its place.
- pydantic validates what comes in from outside; replies and internal values are dataclasses; a closed set of names is a `StrEnum`.
- **Why:** the caller is an agent, which acts on a code and a hint and is thrown off by free text or a traceback (`notes/design-log.md`, decisions 17, 28, 29 and 97). A faulty file named in a field of an `ok` reply is what an agent overlooks.
- **Enforced by:** `test_main.py`, `test_reply.py` and `test_crash.py` in `tests/plugin/cli/blueprint/cli/`, and `tests/plugin/bin/test_blueprint.py`, for the envelope, the statuses, the error codes, a crash and a missing reply; `test_reply.py` also for an `ok` reply that names a faulty file and a partial one that names none. That a command answers `partial` when it should — the tests of the commands that can (`record show`, `unit create`, `unit revise`, `outline revise`). That a command never prints or exits — nothing (judgement).

## C3. Behaviour is tested through the command

- A test of the CLI calls `main(argv)` and asserts on the reply, so it holds when the code behind the command is rearranged. Code that no command reaches yet, or a helper with no command of its own, may be tested directly. The launcher is tested by running `bin/blueprint` as a process.
- Every error code a change introduces a producer for gets a test that produces it.
- Tests mirror the code. The tests of `<path>/<module>.py` are in `tests/<path>/test_<module>.py`. A test folder holds only files that mirror the code, plus `__init__.py`, `conftest.py` for shared fixtures and `support.py` for shared helpers. A hook in `.githooks/` is tested with the script it runs, in that script's test file.
- One test starts a real Claude Code session to prove the plugin's `bin` folder is on the path. It is skipped unless `BLUEPRINT_LIVE=1` is set, and is run by hand when the launcher or the plugin's layout changes.
- **Why:** the reply is the contract the skills depend on; the internals are free to change.
- **Enforced by:** the check `tests` (E2) runs pytest. Running the live test — nothing (judgement).

## C4. Done means ruff, ty, pytest and coverage pass in CI; ruff and ty also run on each commit

- The configuration of ruff, ty, pytest and coverage lives in `pyproject.toml` and nowhere else in the repo. `.python-version` sets the Python the tests run on (the oldest the repo supports) and `required-version` in `pyproject.toml` the uv; both are read locally and by CI.
- `.githooks/pre-commit` runs `ruff format --check`, `ruff check` and `ty check`; `.githooks/commit-msg` checks the form of the commit message (E7); a push runs no check. `.githooks/pytest` runs pytest under coverage; it is not a hook: CI runs it, and so does a developer who runs the tests by hand. All three run each tool on the repo's config alone: they clear git's `GIT_*` variables, `PYTEST_ADDOPTS`, `BLUEPRINT_LIVE` and `COVERAGE_*`, and point `XDG_CONFIG_HOME` at an empty folder, which hides user-level ruff, ty and uv config. `scripts/issue.py start` points git at that folder. CI runs `pre-commit` and `pytest` on each PR and again on each commit to `main`, on Linux (`ubuntu-latest`) only; macOS is checked by the author's own use, and Windows is not supported.
- Coverage counts the lines of `plugin/cli/` and `scripts/` that the tests run, the scripts they start as processes with the tests' own Python included. The total must reach `fail_under` in `pyproject.toml`, and no source file may have statements of which none ran (`scripts/uncovered.py`). A line no test can reach is marked `# pragma: no cover - <reason>`, as a deliberate exception is marked for ruff.
- A finding is fixed, not silenced. A deliberate exception is a `# noqa: <RULE> - <reason>` on the line. A hook is never skipped with `--no-verify`.
- **Why:** a check that runs differently on a laptop and in CI passes in one and fails in the other. The short checks run on each commit, so their findings arrive before the code is presented as finished; the tests take over a minute, so they run in CI only, and a failing test can arrive after it (the user's decision, retrospective of 2026-11-25, #97). `protect-main` does not require a PR to be up to date with `main`, so two PRs that each pass can break `main` together; the run on each commit to `main` shows it at once (#197). A total alone lets a new file that no test runs hide behind the others (#81).
- **Enforced by:** the hooks locally, on a clone where `start` has run and a branch that has `.githooks/`; the check `tests`, required by `protect-main` on PRs. Its run on a commit to `main` blocks nothing; a failure shows on the run and on the README's badge. The minimum and the file at 0% — the check `tests`; `scripts/uncovered.py` — `tests/scripts/test_uncovered.py`. Fixing and not silencing, and not skipping a hook — nothing (judgement).

## C5. A command's arguments have one spelling

- Commands are `blueprint <noun> <verb>`, matched exactly: no abbreviations, no default subcommand, no two verbs that mean nearly the same.
- At most one positional argument, the thing acted on. Everything else is a long flag: `--name value`, or a bare `--name` for a switch; a list repeats the flag. Anything else is refused as `invalid_input`: `--name=value`, a short or abbreviated flag, an unknown flag, a repeated single-value flag, an extra argument.
- Content goes in as JSON on standard input; flags only select and address.
- A value that becomes a file or folder name is matched before use against a pattern that admits no path separator, no leading dot and no control character, and is refused as `invalid_input` otherwise.
- A command validates everything before it writes. Running it twice is either harmless or refused with a code that says why (`conflict`, `not_found`); it never does the work a second time.
- Each command has a test for an extra argument and, if it writes, for a repeated call.
- **Why:** an agent guesses spellings and re-runs after a timeout; one spelling and a safe repeat make a wrong call fail loudly, not act on the wrong thing.
- **Enforced by:** `tests/plugin/cli/blueprint/cli/test_main.py` runs every registered command with an unknown flag; the other tests, for the commands that have them. That each command has them, and the rest — nothing (judgement).

## C6. Until the design log is retired, a change to the plugin updates Blueprint's records, and the log takes no new decisions

- A PR that changes what the plugin does adds or revises the units of the records that describe it (`blueprint/cli`, `blueprint/blueprint`, the skills' and agents' records), in the same PR. A change no unit describes gets one; a unit the change makes untrue is revised.
- A decision about the plugin is written to a record, never to `notes/design-log.md`. A decision about the repo's tooling or the agent's way of working is a contract rule (U2). The log is read only for what has not reached a record or a contract yet, and #166 retires it.
- The rule is temporary: it is revisited when the milestone "Retire the design log" closes.
- **Why:** Blueprint's records describe Blueprint, and are what it will be built from. The CLI's record was written after its code (#182, #184–#186), so its design was reviewed after it was built; a PR that skips the record, or a decision written to the log, widens that gap again.
- **Enforced by:** nothing (judgement); the PR's review is where a missing unit is caught.

## C7. A time is ISO-8601, to the second, with its zone; English is the only language

- A time the code writes, stores or compares is ISO-8601, to the second, in UTC (`2026-12-04T09:13:51Z`). A time read in another form is converted to it first, never compared as text.
- The code sets the form itself: a tool whose output depends on the locale or the time zone runs under `LC_ALL=C` and `TZ=UTC`.
- English is the only language supported. That is an assumption, and it is not tested.
- **Why:** in the review of PR 206, `ps` printed a process's start in the caller's language, so a running session read as dormant and could be taken over without `--force` (#98). One form, set by the code, leaves nothing to the machine it runs on.
- **Enforced by:** nothing (judgement).
