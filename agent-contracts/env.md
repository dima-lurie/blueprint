# Contract: agent ↔ environment

The repo, GitHub and the tools the agent runs. Each rule: claim, why, and how it is enforced.

## E1. Every change starts from an issue and lands through a reviewed PR

- All work starts from an issue; with none yet, file one first (E3). The branch is created with `gh issue develop <n>` and named `<issue#>-<slug>`.
- Nothing is committed to `main` directly.
- **Why:** the PR review is where the user catches what agents write to the repo; every branch traces back to the issue that asked for it.
- **Overrides global:** `dev/dima/` branch prefix.
- **Enforced by:** PR-only `main` — repo ruleset `protect-main`. Issue-first — nothing yet, #5.

## E2. The agent interacts with the repo through `make` targets

- Filing issues, committing, pushing, labels and project items each go through a target, so a block is written once and reused. When a needed target is missing, add it rather than running the raw command.
- **Why:** one place to change how an interaction works; the agent's repo surface is listed and reviewable.
- **Enforced by:** nothing yet — #1 builds the Makefile.

## E3. Work is tracked as issues on the Blueprint project

- Project: https://github.com/users/dima-lurie/projects/3, linked to the repo. File issues with `--project Blueprint`.
- **Why:** the issue is the frozen ask; the project holds status, priority and size, so those facts have one home.
- **Enforced by:** nothing (convention).
