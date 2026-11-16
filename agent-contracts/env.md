# Contract: agent ↔ environment

The repo, GitHub and the tools the agent runs. Each rule: claim, why, and how it is enforced.

## E1. Every change goes through a branch and a reviewed PR

- Nothing is committed to `main` directly. A branch for an issue is named `<issue#>-<slug>` and created with `gh issue develop <n>`.
- Work with no issue yet: open question, see #3.
- **Why:** the PR review is where the user catches what agents write to the repo.
- **Enforced by:** nothing yet — #3.

## E2. The agent interacts with the repo through `make` targets

- Filing issues, committing, pushing, labels and project items each go through a target, so a block is written once and reused. When a needed target is missing, add it rather than running the raw command.
- **Why:** one place to change how an interaction works; the agent's repo surface is listed and reviewable.
- **Enforced by:** nothing yet — #1 builds the Makefile.

## E3. Work is tracked as issues on the Blueprint project

- Project: https://github.com/users/dima-lurie/projects/3, linked to the repo. File issues with `--project Blueprint`.
- **Why:** the issue is the frozen ask; the project holds status, priority and size, so those facts have one home.
- **Enforced by:** nothing (convention).
