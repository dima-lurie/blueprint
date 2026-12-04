# Blueprint

> [!WARNING]
> # 🚧 Work in progress
> **Blueprint is not usable yet.** It is being built in the open, and the part you would use, its skills, does not exist yet. You can install it to look around, but today it brings only the command-line tool: there is nothing to design with yet. Read on for what works today.

[![Tests](https://github.com/dima-lurie/blueprint/actions/workflows/tests.yml/badge.svg?branch=main&event=push)](https://github.com/dima-lurie/blueprint/actions/workflows/tests.yml?query=branch%3Amain) [![Release](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fdima-lurie%2Fblueprint%2Frelease%2Fplugin%2F.claude-plugin%2Fplugin.json&query=%24.version&prefix=v&label=release&color=blue)](https://github.com/dima-lurie/blueprint/releases) [![License](https://img.shields.io/github/license/dima-lurie/blueprint)](LICENSE) ![macOS](https://img.shields.io/badge/macOS-supported-success?logo=apple) ![Linux](https://img.shields.io/badge/Linux-supported-success?logo=linux) [![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/dimalurie)

A design-record system for AI coding agents: it keeps what a system should do, and why, next to the code that does it. It is built for [Claude Code](https://code.claude.com/docs/en/overview); support for other agent harnesses is not planned for now.

## What works today

Blueprint is built in phases. Each is a GitHub issue; its sub-issues are its work, filed when the phase is planned. The table describes `main`; a release can be behind it.

| Phase | What it brings | Status |
| --- | --- | --- |
| [1. The record core](https://github.com/dima-lurie/blueprint/issues/61) | The CLI's record commands: create a record, write and revise its units, show it as JSON or as text, and validate it | ✅ Done |
| [2. Bootstrap](https://github.com/dima-lurie/blueprint/issues/62) | Blueprint's own design, written as its first records with those commands | 🚧 In progress |
| [3. The design skill](https://github.com/dima-lurie/blueprint/issues/63) | A design session with the user that ends in an approved brief | ⬜ Not started |
| [4. The build step and the PR check](https://github.com/dima-lurie/blueprint/issues/64) | Units placed and committed to the record, and records checked on every pull request | ⬜ Not started |
| [5. The implement step](https://github.com/dima-lurie/blueprint/issues/65) | Code written against the record and proven by it | ⬜ Not started |
| [6. The check step](https://github.com/dima-lurie/blueprint/issues/210) | Drift between code and record found | ⬜ Not started |
| [7. The sync step](https://github.com/dima-lurie/blueprint/issues/211) | A record synced against the code: a new step, not yet in Blueprint's design | ⬜ Not started |
| [8. The verify step](https://github.com/dima-lurie/blueprint/issues/212) | Code verified, and evals run, against a record's units: a new step, not yet in Blueprint's design | ⬜ Not started |
| [9. Before 1.0.0](https://github.com/dima-lurie/blueprint/issues/213) | A place for the phases not planned yet | ⬜ Not started |
| [10. Evals of the skills](https://github.com/dima-lurie/blueprint/issues/215) | After 1.0.0: evals of Blueprint's own skills, to improve them | ⬜ Not started |

1.0.0, the first working version, ships when every phase up to the placeholder for phases not planned yet is done; phases may still be added before 1.0.0. There is no date.

No skill exists yet, so nothing guides a design session.

## Install

Paste these into Claude Code:

```
/plugin marketplace add dima-lurie/blueprint
/plugin install blueprint@dima-lurie
```

Blueprint runs on macOS and Linux, and needs [uv](https://docs.astral.sh/uv/). Windows is not supported.

This installs the latest release, from the `release` branch. Today that is 0.2.0, which holds an earlier version of the CLI and no skills: it does not have `record validate` or the `outline` commands yet.

## The idea

- **A record is made of units.** Each decision, constraint or rejected approach is one unit, numbered, standing on its own, with its why. A record holds what was decided, never a description of how the code works today, so it stays true when the code is rewritten.
- **The model judges; a CLI keeps the books.** Skills and agents will do the judgement work with you: what a decision means, whether it is sound. A deterministic command-line tool checks, stores and places the units, so the record's format never depends on a model getting it right.
- **Records are tied to the code that proves them.** A design goes through four steps, design, build, implement and check, one skill each. Implement links each unit to the code and tests that prove it, and check finds where code and record have drifted apart. *(Planned: the implement and check steps are still being designed, in [#43](https://github.com/dima-lurie/blueprint/issues/43) and [#44](https://github.com/dima-lurie/blueprint/issues/44).)*

## What is in this repo

The repo holds two things, kept together for now.

**Blueprint.** [`plugin/`](plugin/) is what a user installs: the plugin's manifest, its license and notice, the `blueprint` launcher and the CLI, a Python program. [`blueprint/`](blueprint/) holds Blueprint's own records: the system in [`blueprint/blueprint`](blueprint/blueprint/), and one record for each component. Read them as text with `plugin/bin/blueprint record show blueprint --format text | jq -r .text`, which needs [uv](https://docs.astral.sh/uv/) and [jq](https://jqlang.org/). [`notes/design-log.md`](notes/design-log.md) holds the decisions not yet moved into a record, and what is still open. Blueprint is moving its design log into its own records now, and the log is retired when that is done.

**How this repo is run.** [`agent-contracts/`](agent-contracts/) holds the rules the agents that work on this repo follow: numbered, each with its why and what enforces it, as a contract between the agent and the code, the environment or the user. [`scripts/`](scripts/) runs the steps of working on an issue and of a release, and checks the form of commit messages; [`.githooks/`](.githooks/) and [`.github/`](.github/) hold the checks that enforce the rules, and [`tests/`](tests/) the repo's tests. None of it ships with the plugin.

## Contributing

Issues and pull requests are not open to outside contributors yet: Blueprint is still being built, and its design is still moving. Blueprint has one contributor, its author. To report a problem or share an idea, [get in touch](#get-in-touch).

## Get in touch

Reading the design, trying the CLI, or thinking of using Blueprint on your own project? I'd like to hear from you: what is clear, what is missing, and what you would need before you used it.

- Email: [dimalurie@gmail.com](mailto:dimalurie@gmail.com)
- LinkedIn: [dima-lurie](https://www.linkedin.com/in/dima-lurie/)
- X: [@DimaLurie](https://x.com/DimaLurie)

If you would like to support Blueprint, you can [buy me a coffee](https://buymeacoffee.com/dimalurie).

## License

Copyright 2026 Dima Lurie. Blueprint is licensed under the [Apache License 2.0](LICENSE); a copy or a fork keeps the [NOTICE](NOTICE) file with it.
