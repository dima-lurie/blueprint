# Contract: agent ↔ repo

Each rule: claim, why, and how it is enforced. Optional: what it overrides, when to revisit.

## R1. During early development, commit and push directly to `main`

- **Why:** a single developer and no records yet; branches and PRs add overhead without buying review.
- **Overrides global:** never commit to main; ask before push.
- **Revisit when:** the first record exists, or a second contributor joins.
- **Enforced by:** nothing (convention).

## R2. Branches are named `<issue#>-<slug>`

- Applies once R1 is retired. Create with `gh issue develop <n>`.
- **Why:** every branch traces back to the issue that asked for it; GitHub links them automatically.
- **Overrides global:** `dev/dima/` branch prefix.
- **Enforced by:** nothing (convention).

## R3. The agent interacts with the repo through `make` targets

- Filing issues, committing, pushing, labels and project items each go through a target, so a block is written once and reused. When a needed target is missing, add it rather than running the raw command.
- **Why:** one place to change how an interaction works; the agent's repo surface is listed and reviewable.
- **Enforced by:** nothing yet — #1 builds the Makefile.

## R4. Work is tracked as issues on a GitHub Project

- **Why:** the issue is the frozen ask; the project holds status, priority and size, so those facts have one home.
- **Enforced by:** nothing yet — the project does not exist (needs `gh auth refresh -s project`).
