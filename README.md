<p align="center"><img src="assets/banner.svg" alt="Blueprint: a grid with two decisions locked in" width="280"></p>

# Blueprint

**Opinionated spec-driven development: the model judges, a CLI keeps the books.**

> [!WARNING]
> # 🚧 Work in progress
> **Blueprint is under construction.** It is being built in the open, and the part you would use, its skills, does not exist yet. You can install it to look around, but today it brings only the command-line tool: there is nothing to design with yet. Read on for what works today.

[![Tests](https://github.com/dima-lurie/blueprint/actions/workflows/tests.yml/badge.svg?branch=main&event=push)](https://github.com/dima-lurie/blueprint/actions/workflows/tests.yml?query=branch%3Amain) [![Release](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fdima-lurie%2Fblueprint%2Frelease%2Fplugin%2F.claude-plugin%2Fplugin.json&query=%24.version&prefix=v&label=release&color=blue)](https://github.com/dima-lurie/blueprint/releases) [![License](https://img.shields.io/github/license/dima-lurie/blueprint)](LICENSE) [![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/dima-lurie/blueprint/badge)](https://scorecard.dev/viewer/?uri=github.com/dima-lurie/blueprint) ![macOS](https://img.shields.io/badge/macOS-supported-success?logo=apple) ![Linux](https://img.shields.io/badge/Linux-supported-success?logo=linux) [![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/dimalurie)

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

This installs the latest release, from the `release` branch. Today that is 0.4.0, which holds the CLI and no skills.

## The idea

- **A record is made of units.** Each decision, constraint or rejected approach is one unit, numbered, standing on its own, with its why. A record holds what was decided, never a description of how the code works today, so it stays true when the code is rewritten.
- **The model judges; a CLI keeps the books.** Skills and agents will do the judgement work with you: what a decision means, whether it is sound. A deterministic command-line tool checks, stores and places the units, so the record's format never depends on a model getting it right.
- **Records are tied to the code that proves them.** A design goes through four steps, design, build, implement and check, one skill each. Implement links each unit to the code and tests that prove it, and check finds where code and record have drifted apart. *(Planned: the implement and check steps are still being designed, in [#43](https://github.com/dima-lurie/blueprint/issues/43) and [#44](https://github.com/dima-lurie/blueprint/issues/44).)*

## How it compares

Blueprint is one of several tools for spec-driven development, where an agent writes down what to build before it builds it. This section sets it beside four well-known ones: what each does well, where each is the better fit, and the pieces elsewhere that come closest to what Blueprint plans. It was checked on 2026-12-04. Each claim about another tool carries a numbered link to its source, listed at the end; tools change, so check the source before you rely on it. An agent looking at this repo for its user has a briefing of its own, [`AGENTS.md`](AGENTS.md).

### What Blueprint claims, and what it has today

Blueprint's claim is that a deterministic engine keeps the books, and the model does the judgement. The engine is the CLI, which calls no model: given the same files, it gives the same answer. The model, through Blueprint's skills and agents, judges what a unit means and whether the code meets it, with tests as the proof.

- **Today:** the engine keeps the record's format and structure. The CLI stores units and records, and refuses a unit that does not fit: well over its length limits, with a title another unit of its kind already has, or naming a unit that is not there. It reports the topics and sections a record's type requires and the record has not covered. These checks run the same way every time, with no model involved.
- **Planned:** the engine is to keep the links from each unit to the code and tests that prove it, and to mark a unit stale when its code, a test or the unit itself changes (the implement step, phase 5). The judgement around them is the model's: an independent verifier is to confirm that the tests prove what the unit claims, and a check step is to compare code and record both ways (phase 6). A sync step (phase 7) is to start from what changed in version control and run both ways, from code to record and from record to code; it is still being built, and not designed yet ([#211](https://github.com/dima-lurie/blueprint/issues/211)). None of this works yet: today Blueprint holds no code to its record.

In the four tools below, as their docs describe them, the bookkeeping is mostly files that a model reads and updates [[3]][3] [[11]][11] [[18]][18], with two partial exceptions: OpenSpec's CLI validates specs and changes and merges a change on archive [[9]][9], and BMAD's `tickets.py` checks the tickets' coverage and links [[14]][14]. Code is checked against the spec by a model, or by tests generated from the spec [[3]][3] [[10]][10] [[15]][15] [[20]][20] [[22]][22].

### Blueprint is opinionated

Blueprint is a highly opinionated framework:

- One way to record a decision: a unit of one of three kinds, decision, constraint or rejected approach, each with a why, within fixed length limits, under a closed list of topics.
- A record holds decisions, never a description of how the code works, and only the current state; git holds the history.
- A fixed workflow: a set order of steps, in the design so far design, build, implement and check, one skill each.
- A CLI that refuses a unit that does not fit, rather than storing it with a warning.
- A record change and its code land in one pull request, so a large design makes a large pull request.
- Claude Code only, on macOS and Linux.

So it is not for you if you want to shape your own spec format or process, work with another agent or on Windows, plan product, UX and delivery (it does none of that), or prototype quickly, where writing down each decision's why costs more than it saves. And it is not for anyone who needs it working today.

### The four tools

- **[GitHub Spec Kit](https://github.com/github/spec-kit)** is an open-source toolkit, with a CLI and commands for over 40 coding agents, Claude Code among them [[1]][1] [[2]][2].
  - *Does well:* a full feature workflow from spec to plan, tasks and code, and a team can adapt it with presets, extensions and workflows [[1]][1]. `/speckit.analyze` reports inconsistencies between the spec, plan and tasks, and `/speckit.converge` compares the code with them and appends the missing work to the tasks [[3]][3].
  - *Compared with Blueprint:* a spec belongs to a feature [[5]][5]; a team can keep it as a living spec after delivery [[6]][6]. A Blueprint record belongs to a system or a component, one unit per decision, each with its why. Spec Kit's core has no command that reconciles the spec, plan and tasks after a change; the team, or an extension, resolves what analyze reports [[5]][5]. Converge is model-run and reads no version control: "This is **not** a diff tool and does **not** track changes" [[4]][4].
  - *The better fit* when you want a spec workflow that works today, with any of many agents, or one your team adapts to its own process.
- **[OpenSpec](https://github.com/Fission-AI/OpenSpec)** is a CLI with skills for over 40 tools, Claude Code among them [[7]][7] [[8]][8].
  - *Does well:* a light layer. The main specs hold the current requirements, each with scenarios; a change is a folder with a proposal that says why, a design, tasks and spec deltas, and archiving it merges the deltas into the main specs [[7]][7] [[9]][9]. Its CLI checks the structure deterministically: `openspec validate` checks specs and changes, and archive applies fixed merge rules [[9]][9].
  - *Compared with Blueprint:* the closest of the four, since both keep the current state and both have a CLI check the format. Its verify skill, run by the model, checks the code against a change and does not block the archive [[10]][10]. When the code moves first, the change's files are edited, by hand or by the AI [[11]][11]. In OpenSpec the why of a change is in its proposal, archived with the change [[7]][7] [[9]][9]; in Blueprint the why is part of each unit, and stays while the decision holds.
  - *The better fit* when you want a light spec layer that works today, with many tools, or one plan shared across several repositories (its Stores, in beta) [[7]][7].
- **[BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)** is free and MIT-licensed: specialist agents for analysis, product, UX, architecture and development, as skills for Claude Code, Codex, Cursor and others [[12]][12].
  - *Does well:* the whole effort, from clarifying an idea to building and verifying it, with planning that grows with the size of the change [[12]][12] [[13]][13]. Each initiative and epic file is the single source of truth at its level [[13]][13]. A script, `tickets.py trace`, checks deterministically that declared requirements are covered and that ticket links are not dangling [[14]][14]. Its build reviews the version-control diff since the build began against the plan, and hands the build to the user after five repair loops [[15]][15].
  - *Compared with Blueprint:* BMAD plans and runs the delivery. Blueprint is narrower: it records the design decisions and, once built, is to hold the code to them.
  - *The better fit* when you want agents to take an idea through product, UX and architecture planning to stories and code.
- **[Kiro](https://kiro.dev)** is an agentic development platform from Amazon, with an IDE, a CLI and a web app; its public repository holds its issue tracker, not its source [[16]][16]. It has a free tier and paid plans [[17]][17].
  - *Does well:* a spec has requirements (or a bug analysis), a design and tasks [[18]][18]. It analyzes the requirements for inconsistencies, ambiguities and gaps before design [[19]][19]. In the IDE, it turns the requirements it can test into properties and tests the code against them with generated inputs; these tests are optional, and when one fails, Kiro can fix the implementation or offer options to fix the spec, the implementation or the test [[20]][20]. When requirements change, Sync Files adds tasks for them, and it marks the tasks the codebase already completes as done [[21]][21]. Its Crew task runner has an independent reviewer read each step's git diff [[22]][22].
  - *Compared with Blueprint:* Kiro tests code against its requirements today [[20]][20]; in Blueprint, tying each unit to its proofs is still being designed. Blueprint is an Apache-2.0 plugin for Claude Code, not a platform of its own [[16]][16].
  - *The better fit* when you want one product that takes a spec to code and tests the code against the spec today.

### At a glance

As the sources describe each tool on 2026-12-04. "Not described" means the sources do not say; "planned" marks what Blueprint does not do yet.

| | The spec checked by | Code checked against the spec by | Starts from a version-control change | Direction | Bounded |
| --- | --- | --- | --- | --- | --- |
| Spec Kit | the model, `/speckit.analyze` [[3]][3] | the model, `/speckit.converge` [[3]][3] | no [[4]][4] | spec to code, missing work becomes tasks [[3]][3]; reconciling the spec is manual [[5]][5] | repeat until converged [[1]][1] |
| OpenSpec | the CLI, `openspec validate` [[9]][9] | the model, verify, advisory [[10]][10] | a change folder [[9]][9] | change to spec on archive [[9]][9]; code to spec by editing [[11]][11] | not described in [[9]][9] [[10]][10] |
| BMAD-METHOD | a script, `tickets.py trace` [[14]][14] | model reviewers on the diff [[15]][15] | yes, the diff since the build began [[15]][15] | code against the plan; a flaw in the plan amends it [[15]][15] | 5 repair loops, then the user [[15]][15] |
| Kiro | Analyze Requirements [[19]][19] | generated property tests, optional [[20]][20]; in Crew, an independent reviewer of each step's git diff [[22]][22] | per step, in Crew's task runner [[22]][22] | requirements to tasks, and tasks marked done from the codebase [[21]][21]; a failing property can change the code or the spec [[20]][20] | in Crew, 3 retries per step, then up to 2 new plans [[22]][22] |
| Blueprint | the CLI, no model (today) | planned: the model, with tests as the proof; the engine keeps the links (phases 5 and 6) | planned, still being built (phase 7, [#211](https://github.com/dima-lurie/blueprint/issues/211)) | planned: both ways ([#211](https://github.com/dima-lurie/blueprint/issues/211)) | not designed |

### The closest pieces

None of the four, as their docs describe them, has in its core a sync that starts from what changed in version control and runs both ways [[4]][4] [[11]][11] [[15]][15] [[21]][21]; that is what Blueprint's sync step is meant to be, still being built ([#211](https://github.com/dima-lurie/blueprint/issues/211)). Some pieces come close:

- **BMAD's build review** starts from version control and is bounded: it reviews the diff since the build began, sends a gap in the intent to the user, amends the plan when the plan was wrong, and hands the build to the user after five loops [[15]][15].
- **[Spec Kit Canon](https://github.com/maximiliamus/spec-kit-canon)**, a community extension for Spec Kit, has spec-first and code-first workflows for drift between spec and code [[23]][23]; its drift-reverse command, run by the model, starts from `git diff <base>...HEAD` [[24]][24].
- **[Tracey](https://github.com/bearcove/tracey)**, outside spec-driven development, links requirements to code and tests with annotations, reports stale references when a requirement's text changes, has a pre-commit check, and comes with an MCP server and a skill for Claude Code and Codex [[25]][25]. **[Duvet](https://github.com/awslabs/duvet)** links implementation and specification both ways, as requirements traceability [[26]][26].

### Sources

Checked on 2026-12-04.

1. Spec Kit, [README](https://github.com/github/spec-kit)
2. Spec Kit, [Integrations](https://github.github.io/spec-kit/integrations/index.html)
3. Spec Kit, [SDD command reference](https://github.github.io/spec-kit/reference/agentic-sdd.html)
4. Spec Kit, [the converge command](https://github.com/github/spec-kit/blob/main/templates/commands/converge.md)
5. Spec Kit, [Evolving specs](https://github.github.io/spec-kit/how-to/evolving-specs.html)
6. Spec Kit, [Persisting specifications](https://github.github.io/spec-kit/how-to/persisting-specs.html)
7. OpenSpec, [README](https://github.com/Fission-AI/OpenSpec)
8. OpenSpec, [Supported tools](https://openspec.dev/docs/supported-tools)
9. OpenSpec, [CLI reference](https://openspec.dev/docs/cli)
10. OpenSpec, [Commands: verify](https://github.com/Fission-AI/OpenSpec/blob/main/docs/commands.md)
11. OpenSpec, [Editing and iterating on a change](https://github.com/Fission-AI/OpenSpec/blob/main/docs/editing-changes.md)
12. BMAD-METHOD, [README](https://github.com/bmad-code-org/BMAD-METHOD)
13. BMAD-METHOD, [How BMad works](https://docs.bmad-method.org/start/how-bmad-works/)
14. BMAD-METHOD, [Ticket tree rules](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/tools/ticket-tree-rules.md)
15. BMAD-METHOD, [the review step of `bmad-build`](https://github.com/bmad-code-org/BMAD-METHOD/blob/main/skills/method/bmad-build/step-04-review.md)
16. Kiro, [README of its public repository](https://github.com/kirodotdev/Kiro)
17. Kiro, [Pricing](https://kiro.dev/pricing/)
18. Kiro, [Specs](https://kiro.dev/docs/specs/)
19. Kiro, [Analyze requirements](https://kiro.dev/docs/specs/analyze-requirements/)
20. Kiro, [Correctness with property-based testing](https://kiro.dev/docs/specs/correctness/)
21. Kiro, [Spec best practices](https://kiro.dev/docs/specs/best-practices/)
22. Kiro, [Crew task runner](https://kiro.dev/docs/crew/features/task-runner/)
23. Spec Kit Canon, [README](https://github.com/maximiliamus/spec-kit-canon)
24. Spec Kit Canon, [the drift-reverse command](https://github.com/maximiliamus/spec-kit-canon/blob/master/extension/commands/drift-reverse.md)
25. Tracey, [README](https://github.com/bearcove/tracey)
26. Duvet, [README](https://github.com/awslabs/duvet)

[1]: https://github.com/github/spec-kit
[2]: https://github.github.io/spec-kit/integrations/index.html
[3]: https://github.github.io/spec-kit/reference/agentic-sdd.html
[4]: https://github.com/github/spec-kit/blob/main/templates/commands/converge.md
[5]: https://github.github.io/spec-kit/how-to/evolving-specs.html
[6]: https://github.github.io/spec-kit/how-to/persisting-specs.html
[7]: https://github.com/Fission-AI/OpenSpec
[8]: https://openspec.dev/docs/supported-tools
[9]: https://openspec.dev/docs/cli
[10]: https://github.com/Fission-AI/OpenSpec/blob/main/docs/commands.md
[11]: https://github.com/Fission-AI/OpenSpec/blob/main/docs/editing-changes.md
[12]: https://github.com/bmad-code-org/BMAD-METHOD
[13]: https://docs.bmad-method.org/start/how-bmad-works/
[14]: https://github.com/bmad-code-org/BMAD-METHOD/blob/main/tools/ticket-tree-rules.md
[15]: https://github.com/bmad-code-org/BMAD-METHOD/blob/main/skills/method/bmad-build/step-04-review.md
[16]: https://github.com/kirodotdev/Kiro
[17]: https://kiro.dev/pricing/
[18]: https://kiro.dev/docs/specs/
[19]: https://kiro.dev/docs/specs/analyze-requirements/
[20]: https://kiro.dev/docs/specs/correctness/
[21]: https://kiro.dev/docs/specs/best-practices/
[22]: https://kiro.dev/docs/crew/features/task-runner/
[23]: https://github.com/maximiliamus/spec-kit-canon
[24]: https://github.com/maximiliamus/spec-kit-canon/blob/master/extension/commands/drift-reverse.md
[25]: https://github.com/bearcove/tracey
[26]: https://github.com/awslabs/duvet

## What is in this repo

The repo holds two things, kept together for now.

**Blueprint.** [`plugin/`](plugin/) is what a user installs: the plugin's manifest and icon, its license and notice, the `blueprint` launcher and the CLI, a Python program. [`blueprint/`](blueprint/) holds Blueprint's own records: the system in [`blueprint/blueprint`](blueprint/blueprint/), and one record for each component. Read them as text with `plugin/bin/blueprint record show blueprint --format text | jq -r .text`, which needs [uv](https://docs.astral.sh/uv/) and [jq](https://jqlang.org/). [`notes/design-log.md`](notes/design-log.md) holds the decisions not yet moved into a record, and what is still open. Blueprint is moving its design log into its own records now, and the log is retired when that is done.

**How this repo is run.** [`agent-contracts/`](agent-contracts/) holds the rules the agents that work on this repo follow: numbered, each with its why and what enforces it, as a contract between the agent and the code, the environment or the user. [`scripts/`](scripts/) runs the steps of working on an issue and of a release, and checks the form of commit messages; [`.githooks/`](.githooks/) and [`.github/`](.github/) hold the checks that enforce the rules, and [`tests/`](tests/) the repo's tests. None of it ships with the plugin.

[`AGENTS.md`](AGENTS.md) briefs an AI agent that looks at Blueprint for its user. An agent that works on the repo itself starts from [`CLAUDE.md`](CLAUDE.md), which loads the contracts.

## Contributing

Proposals are welcome as issues, through the Proposal form; pull requests are not open. See [CONTRIBUTING.md](CONTRIBUTING.md). To report a security vulnerability, follow [SECURITY.md](SECURITY.md), never in an issue.

## Get in touch

Reading the design, trying the CLI, or thinking of using Blueprint on your own project? I'd like to hear from you: what is clear, what is missing, and what you would need before you used it.

- Email: [dimalurie@gmail.com](mailto:dimalurie@gmail.com)
- LinkedIn: [dima-lurie](https://www.linkedin.com/in/dima-lurie/)
- X: [@DimaLurie](https://x.com/DimaLurie)

If you would like to support Blueprint, you can [buy me a coffee](https://buymeacoffee.com/dimalurie).

## License

Copyright 2026 Dima Lurie. Blueprint is licensed under the [Apache License 2.0](LICENSE); a copy or a fork keeps the [NOTICE](NOTICE) file with it.
