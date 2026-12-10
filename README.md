<p align="center"><img src="assets/banner.svg" alt="Blueprint: a grid with two decisions locked in" width="280"></p>

# Blueprint

**Opinionated spec-driven development: the model judges, a CLI keeps the books.**

> [!WARNING]
> # 🚧 Work in progress
> **Blueprint is under construction.** Its lifecycle skills, the part you would use, do not exist yet. Installing it today brings the command-line tool, and a skill and a session-start note that tell Claude to change records only through it.

<div align="center">

[![Tests](https://github.com/dima-lurie/blueprint/actions/workflows/tests.yml/badge.svg?branch=main&event=push)](https://github.com/dima-lurie/blueprint/actions/workflows/tests.yml?query=branch%3Amain) [![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fdima-lurie%2Fblueprint%2Fbadges%2Fcoverage.json)](https://github.com/dima-lurie/blueprint/actions/workflows/tests.yml?query=branch%3Amain) [![Units implemented](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fdima-lurie%2Fblueprint%2Fbadges%2Funits.json)](blueprint) [![Release](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fdima-lurie%2Fblueprint%2Frelease%2Fplugin%2F.claude-plugin%2Fplugin.json&query=%24.version&prefix=v&label=release&color=blue)](https://github.com/dima-lurie/blueprint/releases) [![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/dima-lurie/blueprint/badge)](https://scorecard.dev/viewer/?uri=github.com/dima-lurie/blueprint) [![OpenSSF Best Practices](https://www.bestpractices.dev/projects/17510/badge)](https://www.bestpractices.dev/projects/17510)<br>
![macOS](https://img.shields.io/badge/macOS-supported-success?logo=apple) ![Linux](https://img.shields.io/badge/Linux-supported-success?logo=linux)<br>
[![License](https://img.shields.io/github/license/dima-lurie/blueprint)](LICENSE) [![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/dimalurie)

</div>

A design-record system for AI coding agents: it keeps what a system should do, and why, next to the code that does it. Built for [Claude Code](https://code.claude.com/docs/en/overview); other agent harnesses are not planned for now.

## What works today

- **Works:** the CLI's record commands. Create a record and place it in the tree, write and revise its units, show it as JSON or as text, and validate it. In a repository with records, the plugin tells Claude to change them only through the CLI, with the skill `/blueprint:records` to say how; the skill `/blueprint:init` sets up a repository's first records with you.
- **Not yet:** the lifecycle skills, so nothing guides a design session.
- **The plan:** phases, each a GitHub issue, on the [project board](https://github.com/users/dima-lurie/projects/3). 1.0.0, the first working version, ships when the phases planned before it are done; phases may still be added. There is no date.

This page describes `main`; a release can be behind it.

## Install

Paste these into Claude Code:

```
/plugin marketplace add dima-lurie/workbench
/plugin install blueprint@workbench
```

- Runs on macOS and Linux, and needs [uv](https://docs.astral.sh/uv/). Windows is not supported.
- At the start of each session, the plugin says so when uv or git is missing or the system is not macOS or Linux, and says nothing when all is well.
- A repository pins the Blueprint release it uses in `.blueprint.toml`, which `blueprint repo setup` (or the skill `/blueprint:init`) writes. The `blueprint` command runs that release there, whatever release of the plugin is installed; the skills and hooks are the installed plugin's ([#387](https://github.com/dima-lurie/blueprint/issues/387)). When a newer release is out, the session start says so, and Claude knows how to move the repository to it in a PR of its own.
- Installs the latest release, from the `release` branch. Today that is 0.8.0: the CLI, the skills records and init, and session-start notes that steer Claude to it for records and say when a newer release is out; no lifecycle skills yet.

## With caliper

[caliper](https://github.com/dima-lurie/caliper), the tooling this repo runs on (issues, a board, commits, releases and a Python gate, for work with an AI agent), is in the same marketplace, [workbench](https://github.com/dima-lurie/workbench). A new project can start with both: install the two plugins, then start the repo as caliper's README says.

## The idea

- **A record is made of units.** Each decision, constraint or rejected approach is one numbered unit with its why. A record holds what was decided, never how the code works today, so it stays true when the code is rewritten.
- **The model judges; a CLI keeps the books.** Skills and agents will do the judgement with you. A deterministic CLI, which calls no model, checks, stores and places the units, so the format never depends on a model getting it right.
- **Records are tied to the code that proves them.** A design goes through four steps: design, build, implement and sync. Implement links each unit to its code and tests; a check in the CLI finds the units whose code, tests, wording or cited units changed, and blocks the merge until none of them is stale. *(Planned: sync is designed, and its build is planned in [#211](https://github.com/dima-lurie/blueprint/issues/211); implement is still being designed, in [#43](https://github.com/dima-lurie/blueprint/issues/43).)*

## How it compares

Blueprint beside four well-known tools for spec-driven development, as their own docs described them on 2026-12-04. Tools change, so check a tool's docs before you rely on a cell. An AI agent looking at this repo for its user has its own briefing, [`AGENTS.md`](AGENTS.md).

### Blueprint today and planned

| | Today | Planned |
| --- | --- | --- |
| **The record's format** | The CLI stores units and records, and refuses a unit that does not fit. It reports the topics a record has not covered. No model is involved. | No change |
| **Code against the record** | Nothing: Blueprint holds no code to its record yet. | The CLI keeps the links from each unit to its code and tests, and marks a unit stale when its code, a test, the unit itself or a unit it cites changes. The model judges whether the tests prove the unit. |
| **Sync after a change** | Nothing. | Just before the merge, judges each unit the CLI's check reports stale and brings the record up to date, raising with the user what it is unsure of. Designed; its build is planned in [#211](https://github.com/dima-lurie/blueprint/issues/211). |

### The four tools

| Tool | What it is | Does well | The better fit when you want |
| --- | --- | --- | --- |
| [GitHub Spec Kit](https://github.com/github/spec-kit) | An open-source toolkit: a CLI and commands for over 40 coding agents, Claude Code among them | A full feature workflow, from spec to plan, tasks and code, that a team can adapt | A spec workflow that works today, with many agents, shaped to your own process |
| [OpenSpec](https://github.com/Fission-AI/OpenSpec) | A CLI with skills for over 40 tools, Claude Code among them | A light layer: specs hold the current requirements, and a change folder merges into them on archive | A light spec layer that works today, or one plan shared across several repositories (its Stores, in beta) |
| [BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | Specialist agents, as skills, for analysis, product, UX, architecture and development | The whole effort, from an idea to built and verified code | Agents that take an idea through product, UX and architecture to stories and code |
| [Kiro](https://kiro.dev) | An agentic development platform from Amazon: an IDE, a CLI and a web app | Specs with requirements, design and tasks; in the IDE, code tested against the requirements it can test | One product that takes a spec to code and tests the code against it today |

### How each checks

| Tool | The spec is checked by | Code is checked against the spec by | Starts from a version-control change | Direction |
| --- | --- | --- | --- | --- |
| Spec Kit | The model | The model | No | Spec to code; reconciling the spec is manual |
| OpenSpec | The CLI | The model, advisory | A change folder | Change to spec on archive; code to spec by editing |
| BMAD-METHOD | A script | Model reviewers, on the diff | Yes, the diff since the build began | Code against the plan; a flaw in the plan amends it |
| Kiro | Its requirements analysis | Generated property tests, optional; in its Crew task runner, an independent reviewer of each step's git diff | Per step, in the Crew task runner | Requirements to tasks, and tasks marked done from the codebase; a failing test can change the code or the spec |
| **Blueprint** | The CLI, no model (today) | Planned: the model, with tests as the proof | Planned | Planned: both ways |

None of the four, as their docs describe them, has in its core a sync that starts from a version-control change and runs both ways; that is what Blueprint's sync step is meant to be. The closest pieces elsewhere: BMAD's build review; [Spec Kit Canon](https://github.com/maximiliamus/spec-kit-canon), a community extension for Spec Kit; and, outside spec-driven development, [Tracey](https://github.com/bearcove/tracey) and [Duvet](https://github.com/awslabs/duvet).

### Blueprint is opinionated

- **One way to record a decision:** a unit of one of three kinds (decision, constraint, rejected approach), each with a why, within length limits, under a closed list of topics.
- **Decisions only:** a record never describes how the code works, and holds only the current state; git holds the history.
- **A fixed workflow:** a set order of steps; in the design so far, design, build, implement and sync, one skill each.
- **A strict CLI:** it refuses a unit that does not fit, rather than storing it with a warning.
- **One pull request:** a record change and its code land together, so a large design makes a large pull request.
- **Claude Code only,** on macOS and Linux.

It is not for you if you want your own spec format or process, another agent or Windows, planning of product, UX and delivery, or quick prototypes. And it is not for anyone who needs it working today.

## What is in this repo

| Path | What it holds | Ships with the plugin |
| --- | --- | --- |
| [`plugin/`](plugin/) | What a user installs: the manifest, the `blueprint` launcher and the CLI, a Python program | Yes |
| [`blueprint/`](blueprint/) | Blueprint's own records: the system in [`blueprint/blueprint`](blueprint/blueprint/), and one record for each component | No |
| [`.blueprint.toml`](.blueprint.toml) | The Blueprint release this repo's own records are kept with; CI checks them with the CLI in the tree | No |
| [`agent-contracts/`](agent-contracts/) | The rules the agents working on this repo follow, each with its why and what enforces it | No |
| [`.caliper.toml`](.caliper.toml), [`Makefile`](Makefile), [`.githooks/`](.githooks/), [`.github/`](.github/), [`tests/`](tests/) | The repo's tooling is [caliper](https://github.com/dima-lurie/caliper), at the version `.caliper.toml` pins, which the caliper plugin runs; `make setup` points git at the hooks; most of `.githooks/` and `.github/` is written by `caliper repo setup`. The tests | No |

- Read the records as text: `plugin/bin/blueprint record show blueprint --format text | jq -r .text` (needs [uv](https://docs.astral.sh/uv/) and [jq](https://jqlang.org/)).
- An agent that works on the repo starts from [`CLAUDE.md`](CLAUDE.md), which loads the contracts.

## Contributing

Proposals are welcome as issues, through the Proposal form, and so are bug reports, through the Bug report form; pull requests are not open. See [CONTRIBUTING.md](CONTRIBUTING.md). Report a security vulnerability privately, as [SECURITY.md](SECURITY.md) says, never in an issue.

## Get in touch

Reading the design, trying the CLI, or thinking of using Blueprint? I'd like to hear what is clear, what is missing, and what you would need before you used it.

- Email: [dimalurie@gmail.com](mailto:dimalurie@gmail.com)
- LinkedIn: [dima-lurie](https://www.linkedin.com/in/dima-lurie/)
- X: [@DimaLurie](https://x.com/DimaLurie)
- Support: [buy me a coffee](https://buymeacoffee.com/dimalurie)

## License

Copyright 2026 Dima Lurie. Licensed under the [Apache License 2.0](LICENSE); a copy or a fork keeps the [NOTICE](NOTICE) file with it.
