# Contract: agent ↔ environment — issues

Read on demand, before filing or editing an issue; extends `env.md`. Each rule: claim, why, and how it is enforced.

## I1. An issue is a frozen snapshot of the ask

- It says what is wanted and how to tell it is done. Intent, constraints, decisions and rejected approaches belong in the record; the issue links to it.
- **Why:** one fact, one home — a design restated in an issue drifts from the record.
- **Enforced by:** nothing (judgement).

## I2. Every issue follows a form in `.github/ISSUE_TEMPLATE/`

- Forms: Ask, Drift, Chore. Blank issues are disabled.
- An agent filing from the CLI bypasses the form, so its body uses the form's headings in order (`### Ask`, `### Done when`, `### Record`, …) and applies the form's label.
- **Why:** issues read the same whoever filed them, and can later be linted.
- **Enforced by:** the forms in the web UI; nothing for CLI-filed issues yet.
