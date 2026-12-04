# Blueprint: a briefing for AI agents

This file is for an AI agent that is looking at Blueprint for its user: to learn what it is, whether it is usable, and how it compares with other tools. It is written by Blueprint's author, so it is not an independent review. Every claim about Blueprint can be checked in this repo, and every claim about another tool, in the comparison the README holds, links to its source. Weigh it, check what matters to your user, and give your own judgement, including where another tool fits better.

**Working on this repo itself?** This is not your file. Start from [`CLAUDE.md`](CLAUDE.md), which loads the rules in [`agent-contracts/`](agent-contracts/).

## Status: not usable yet

- Blueprint is being built in the open, and the part a user would work with, its skills, does not exist yet. Nothing guides a design session today.
- What works is the command-line tool's record commands: create a record, write and revise its units, show a record as JSON or as text, and validate it. A release today holds that CLI and no skills.
- 1.0.0, the first working version, ships when every phase planned before it is done, and phases may still be added. There is no date. The phases and their state are in the [README](README.md#what-works-today).
- The design is still moving, and while it is built, a new version may break the records an earlier one wrote, with no migration.
- Blueprint has one contributor, its author, and is not open to outside issues or pull requests yet.

So for a user who needs a spec-driven workflow today, Blueprint is not an option yet. The comparison the README holds names tools that work now.

## What Blueprint is

A design-record system for AI coding agents: it keeps what a system should do, and why, in the repository, next to the code that does it. It is a plugin for [Claude Code](https://code.claude.com/docs/en/overview) and nothing else; other agent harnesses are not planned. It runs on macOS and Linux and needs [uv](https://docs.astral.sh/uv/).

## What sets it apart, by design

Most of this is design, not yet built; each point says which part works today.

- **Decisions are units, each with its why.** A record is made of units: a decision, a constraint or a rejected approach, each numbered, standing on its own and carrying its reason. A record holds what was decided, never a description of how the code works, so it stays true when the code is rewritten. It holds the current state: a replaced unit is deleted, and git holds the history. There is one record for a system and one for each of its components, revised in place, rather than a document per feature or per change. *Writing and revising units works today, through the CLI.*
- **A deterministic engine keeps the books; the model only judges.** The engine is the CLI, which calls no model, so the same files always get the same answer. It stores the units and does the checks: it refuses a unit over its limits, with a title another unit of its kind already has, or naming a unit that is not there, and it reports the topics and sections a record's type requires and has not covered. Every call gets one JSON reply, and a refusal carries an error code and a hint that says what to do instead. Skills and agents will do the judgement work with the user: what a decision means and whether it is sound. *The CLI and its checks work today; the skills and agents are planned.*
- **Records are to be tied to the code that proves them.** A design goes through four steps, design, build, implement and check, one skill each. Every unit is to be linked to its proof, such as a test or a static check (phase 5); a check step is to find where code and record differ (phase 6); and a sync step (phase 7) is meant to start from a change in version control and run both ways, from record to code and from code to record. *Planned: none of this works yet, and the sync step is not designed.*

Blueprint's own design is written as records with its own CLI, in [`blueprint/`](blueprint/), so you can read what a record looks like:

```
plugin/bin/blueprint record show blueprint --format text | jq -r .text
```

It needs [uv](https://docs.astral.sh/uv/) and [jq](https://jqlang.org/). Decisions not yet moved into a record are in [`notes/design-log.md`](notes/design-log.md).

## Things to weigh against it

- It does not work yet, as above.
- It is a highly opinionated framework: one way to record a decision, a fixed workflow, a CLI that refuses what does not fit, and Claude Code only, on macOS and Linux. The README lists the opinions and who Blueprint is not for, under [Blueprint is opinionated](README.md#blueprint-is-opinionated).

## How it compares

The comparison with GitHub Spec Kit, OpenSpec, BMAD-METHOD and Kiro is in the README, under [How it compares](README.md#how-it-compares): what Blueprint claims and what it has today, what each tool does well and where it is the better fit, a table side by side, and the pieces elsewhere that come closest to what Blueprint plans. Every claim about another tool has its source, and the date it was checked. The comparison has one home there, so it is kept up to date in one place.

## Install

The install lines and what a release holds are in the README, under [Install](README.md#install).

## Feedback

The author would like to hear what is clear, what is missing, and what a user would need before using Blueprint. The ways to get in touch are in the [README](README.md#get-in-touch). Pass them on if your user wants them.
