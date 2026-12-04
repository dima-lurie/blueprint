# Blueprint

A design-record system for [Claude Code](https://docs.claude.com/en/docs/claude-code/overview): it keeps what a system should do, and why, next to the code that does it.

> **Status: not usable yet.** Blueprint is being built in the open, and the part you would use, its skills, does not exist yet. Read on for what works today.

## The idea

- **A record is made of units.** Each decision, constraint or rejected approach is one unit, numbered, standing on its own, with its why. A record holds what was decided, never a description of how the code works today, so it stays true when the code is rewritten.
- **The model judges; a CLI keeps the books.** Skills and agents do the judgement work with you: what a decision means, whether it is sound. A deterministic command-line tool checks, stores and places the units, so the record's format never depends on a model getting it right.
- **Records are tied to the code that proves them.** A design goes through four steps, design, build, implement and check, one skill each. Implement links each unit to the code and tests that prove it, and check finds where code and record have drifted apart. *(Planned: the implement and check steps are still being designed, in [#43](https://github.com/dima-lurie/blueprint/issues/43) and [#44](https://github.com/dima-lurie/blueprint/issues/44).)*

## What works today

The CLI's record commands: create a record, write and revise its units, show it as JSON or as text, and validate it. Blueprint's own design is written with them: its records are in [`blueprint/`](blueprint/).

No skill exists yet, so nothing guides a design session. Release 0.2.0, on the `release` branch, holds an earlier CLI and nothing else: there is no reason to install it yet. The [build order](notes/design-log.md#build-order) says what comes next.

## What is in this repo

The repo holds two things, kept together for now.

**Blueprint.** [`plugin/`](plugin/) is what a user installs: the plugin's manifest, the `blueprint` launcher and the CLI, a Python program. [`blueprint/`](blueprint/) holds Blueprint's own records: the system in [`blueprint/blueprint`](blueprint/blueprint/), and one record for each component. Read them as text with `plugin/bin/blueprint record show blueprint --format text`, which needs [uv](https://docs.astral.sh/uv/). [`notes/design-log.md`](notes/design-log.md) holds the decisions not yet moved into a record, the build order, and what is still open.

**How this repo is run.** Most of the code here is written by Claude Code agents, under rules written for them. [`agent-contracts/`](agent-contracts/) holds those rules: numbered, each with its why and what enforces it, as a contract between the agent and the code, the environment or the user. [`scripts/`](scripts/) runs the steps of working on an issue and of a release; [`.githooks/`](.githooks/) and [`.github/`](.github/) hold the checks that enforce the rules. None of it ships with the plugin.
