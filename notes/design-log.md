# Blueprint — design log (pre-format)

Working notes from the founding design conversation. Superseded by blueprint's own first record once the record format exists.

## Settled

1. **Unified system.** One record model replaces the separate feature and prompt record kinds.
2. **Claude Code plugin only.** Skills do the judgement work; a bundled Python CLI (uv, JSON contract) owns bookkeeping, lint and anchors. No agent-neutrality goal.
3. **One record, many targets.** A record lists its targets; each is `generated` (compiled from the record, never edited by hand) or `implemented` (written, then proven against the record).
4. **Ownership split — one fact, one home, across systems.**
   - Code owns *what the system does*.
   - The record owns *what it should do and why*: intent, constraints, decisions (implementation decisions included), rejected approaches. It never describes how the code works.
   - A ticket is a frozen snapshot of the ask; it links to the record.
   - The second brain is a derived cache of code; it links to records for "why".
5. **Conflicts are typed.** Code ≠ record = drift (judgement: bug or intended change). Ticket ≠ record = expected (record wins). Brain ≠ code = stale cache (regenerate). Brain restating "why" = a second home (link instead).
6. **Every record item needs proof.** Proofs are tests of the record, not unit tests. Kinds: behavioural (run it), structural (static check), absence (for rejections), text/eval (for generated targets). An item that only judgement can decide is declared `unproven: <why>` and counted.
7. **Record ≠ test suite.** Tests carry the precise "what". The record carries the claim, the why, the rejected alternatives, and stays outside the implementer's reach, so changing a proof is a design decision rather than an edit.
8. **Item lifecycle.** `open → claimed` (implementer attaches anchors, proofs and a justification) `→ verified` (an independent verifier confirms the proofs pass and actually test the claim, e.g. by breaking the anchored code) `→ stale` (anchored code or proof changed) `→ claimed`.
9. **Anchors = pointer + fingerprint.** File + line range + hash of the range. The diff since the baseline classifies each changed block: above the range shifts it, below is ignored, overlapping or directly adjacent marks it touched → re-hash. Hash on whitespace-normalised content. Renames are followed via `git diff -M`; moved code is relocated by hash search; otherwise the anchor is `lost`. States: intact, shifted, moved, changed, lost.
10. **Proofs are anchored too**, so weakening a test makes its item stale exactly like changing the code does.
11. **Labels in the record, ranges in a lockfile.** The record carries a readable anchor label (`path::symbol`). A CLI-owned lockfile carries the exact range, hash and state. The baseline is the commit that last wrote the lockfile, which survives squash merges.
12. **Four-step lifecycle, one skill per step.** `design` (a session that defines the intent) → `build` (takes the design session and writes the record file) → `implement` (writes the code, or generates the file for a `generated` target) → `check` (both ways: the implementation meets the record, and everything implemented is in the record). Each step has its own structure and instructions. Modelled on architecture decision records.
13. **Design keeps a brief.** During the design session the agent maintains a dedicated working file; `build` takes that file as its input, not the conversation.
14. **The record holds current state; git holds history.** A replaced unit is deleted from the record. The unit that replaces it carries `supersedes <short-hash> <id>`, where the hash is the `main` commit that last contained the old unit. How a decision changed is read from git by following these pointers. Why: superseded entries kept in the record bloat it.
15. **The record is made of units.** A unit is a decision, a constraint or a rejected approach. Each is standalone, numbered (`D003`) and carries its justification. Units are written through the CLI, which enforces length limits, so no unit grows into prose.
16. **The record is pure.** No implementation detail and no investigation numbers, so the implementation is not biased by it.
17. **Anything verified goes through the CLI.** A check that is decided to be needed is a CLI command; a failure returns a hint that tells the model what to fix, which keeps the session context small.
18. **Units get their final form during design.** When something settles, the agent says it is settling a unit, writes it to the brief and shows it; the user confirms the meaning then. The brief interruption is accepted as long as it is communicated clearly.
19. **Inside a design session a unit is simply replaced.** No superseding and no renumbering while the design is still open; an idea that was dropped moves to a rejected approach when it is worth keeping. Superseding only concerns what has reached `main`.
20. **`design` owns meaning; `build` only places units.** `design` works with the user and ends when every unit is confirmed and no open question remains. `build` takes the brief and the current record and decides, per unit, whether it is new, a revision or a retirement, whether it contradicts a unit the session did not touch, and whether it is pure. `build` never invents or resolves: a conflict or a gap goes back to `design`. A design on an existing record starts from that record; `build` refuses if the record moved since.
21. **The build step runs two agents.** A builder places the units and must pass the CLI checks. A reviewer, which sees only the brief and the record diff, reports any unit whose meaning changed and any conflict the builder missed; it fixes nothing. Why: a writer judging its own work tends to approve it.
22. **Unit ids are `D003.01`: kind, number, revision.** `D` decision, `C` constraint, `R` rejected approach. The number is the unit's identity for life and is never reused after the unit is retired; references use the number alone (`D003`). The revision is zero-padded, starts at `.01` and is set by the CLI at build, once per change that reaches `main`; a revised unit carries the hash of the `main` commit that held its previous form. A new number is used only for a structural change (units merged or split), and only that case carries the `supersedes` pointer of #14.
23. **Ids stay small; what can change sits beside them.** Each kind has its own counter (`D003`, `C003` and `R003` can coexist). A relation between units is a field (`of: D003`), never part of the id. In the brief a new unit has a temporary id (`D-new-1`) and gets its number at build. A reference from outside the record is prefixed with the record's name (`auth:D003`).
24. **The brief lives in the issue's worktree, git-ignored.** The CLI writes one structured JSON file per unit and shows a unit to the user as plain text; `build` reads the brief through the CLI. Beside units the brief holds open questions, which block `build`, and investigation notes, which never reach the record. It survives restarts, never reaches `main`, and goes when the worktree is removed. Accepted cost: the brief-against-record check runs locally at build and cannot be re-run on the PR.
25. **A unit has three written fields.** `title` (80 characters), `statement` (what is decided, required or rejected; 300 characters) and `why` (300 characters), plus an optional `of` naming the unit it belongs to. The CLI fills `id` and `previous`. Limits count characters, not words: a built-in rule with one meaning. The CLI tolerates up to 10% over a limit, so a unit is not refused for 312 against 300; the tolerance is internal and the agent is only ever told the stated limit. The limits are starting values, to be tuned on real units; the limit is what keeps a unit to one decision. Whether a unit names the proof it wants is left to the implement step.
26. **The agent asks the CLI for the schema, then writes through it.** The CLI returns the schema of what is to be written (a pydantic model: what a unit is, each field's type and description). The agent passes the field values back; the CLI answers ok, or an error with a hint. Why: the limits and field meanings have one home, the model, and are not restated in the skill.
27. **How the write calls behave.** The schema covers only the fields the agent writes. Values go in as JSON on stdin. An error lists every failing field at once, with the limit and the actual count. Ok returns the unit as plain text, which is what the user is shown. Open questions and notes use the same calls as units.
28. **A skill starts with one CLI call that returns its contract.** The call (`design start`) returns the envelope every command shares (`ok`; on failure `error`, `message`, `hint`), the commands this skill may use, and the schemas for what it writes. Error codes are a fixed list: `invalid_input`, `unknown_command`, `not_allowed_now`, `not_found`, `conflict`, `environment`, `internal`. Each hint says what can be done instead.
29. **An internal error asks the user to report it.** No traceback is printed; the CLI saves the details to a local file and the hint tells the agent to tell the user and offer to file a bug on the Blueprint repo. The agent does not file it unasked: the report leaves the user's project.
30. **The CLI is stateless; the stage is worked out from the files.** No stored stage that can go out of sync. A fact that cannot be worked out is stored on the thing it describes: confirmation on the unit, the reviewer's verdict with a fingerprint of what was reviewed. Every reply carries `next`, what can be done now, and `status` returns the same on demand. The CLI enforces the order.
31. **The record is a schema'd data file, not Markdown.** The agent passes field content; the CLI owns the document's structure. Why: parsing fields out of Markdown needs regex validators, and validation and migrations become hard; the reader is the agent, and a human rarely reads the file. The LLM keeps the judgement; defining the document is the CLI's job.

## Parked

- Tags on records or units — may bloat and go unmaintained; not needed to ship (#33).
- Hooks or other automatic triggers for staleness checks — check runs when asked for now.

## Tentative

- Record layout: JSON; a folder per record with one file per unit, plus a small record file (name, schema version). A human view is rendered on demand, never stored.
- Record types: the unit stays universal. A target type (skill, code, …) is defined in the CLI as a list of required topics; a unit may name its `topic`; `build` refuses while a required topic has no unit and is not marked not-applicable.
- A record has a full name and a short name (`auth`); the short name is what outside references use.

## Open

- Relationships between records (#32).
- Two branches allocating the same unit number.
- How to verify that the built record represents the decisions of the design session.
- Purity (#16) against #4 ("implementation decisions included") and #11 (anchor labels in the record) — to settle with the implement step.
- Whether a rejected approach ever leaves the record other than by being superseded.
