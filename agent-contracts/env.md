# Contract: agent ↔ environment

The repo, GitHub and the tools the agent runs. Each rule: claim, why, and how it is enforced.

## E1. Every change starts from an issue and lands through a reviewed PR

- All work starts from an issue; with none yet, file one first (E3). The branch is created with `gh issue develop <n>` and named `<issue#>-<slug>`.
- Nothing is committed to `main` directly.
- **Why:** the PR review is where the user catches what agents write to the repo; every branch traces back to the issue that asked for it.
- **Overrides global:** `dev/dima/` branch prefix.
- **Enforced by:** PR-only `main` — repo ruleset `protect-main`. Issue-first — nothing yet, #5.

## E2. Standard tools are used directly; scripts exist for multi-step sequences

- git and gh are run as-is. Contracts state only the project-specific parts (labels, project, form headings).
- A sequence of several steps that must run in order — starting or finishing work on an issue — gets one script, so no step is skipped.
- **Why:** the agent already knows standard tools, so a wrapper adds names to learn without adding knowledge. Skipped steps are what actually fails.
- **Enforced by:** nothing (judgement). The start/finish script is #7.

## E3. Work is tracked as issues on the Blueprint project

- Project: https://github.com/users/dima-lurie/projects/3, linked to the repo. File issues with `--project Blueprint`.
- **Why:** the issue is the frozen ask; the project holds status, priority and size, so those facts have one home.
- **Enforced by:** nothing (convention).
