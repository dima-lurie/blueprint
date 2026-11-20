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

## Parked

- Hooks or other automatic triggers for staleness checks — check runs when asked for now.

## Tentative

- History: the record holds current state and git holds history; a replacing decision says what it replaced and why; rejected approaches are never pruned. Not explicitly confirmed.
