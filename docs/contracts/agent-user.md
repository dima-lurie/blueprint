# Contract: agent ↔ user

Each rule: claim, why, and how it is enforced. Global communication rules (plain-language summary first, one question at a time) are not restated here.

## U1. Settled decisions are written to their home in the same turn

- A decision reached in conversation goes to a contract, a record or an issue — not left in chat or agent memory.
- **Why:** chat is lost and memory is private to the agent; the repo is what both sides can revisit.
- **Enforced by:** nothing (judgement).

## U2. Contracts change only with the user's approval

- The agent proposes a change to a rule; the user approves it before it is committed.
- **Why:** contracts bind the agent; it must not loosen its own rules.
- **Enforced by:** nothing (judgement).

## U3. An explicit request covers the outward-facing acts it needs

- A request such as "create the repo" or "build and merge" authorizes the issues, labels, commits and pushes needed to carry it out. Anything beyond that scope is asked first.
- **Why:** asking again for an act the user just requested is noise; the scope keeps it bounded.
- **Overrides global:** ask before push (within the request's scope).
- **Enforced by:** nothing (judgement).
