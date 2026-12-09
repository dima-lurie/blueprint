# Blueprint

A unified design-record system, shipped as a Claude Code plugin. Repo: https://github.com/dima-lurie/blueprint

**No backward compatibility while Blueprint is being built.** It has one user, its author. A change may break the records, files and replies an earlier version made: it needs no migration or compatibility path, and such a break is not a breaking change in E7's sense, so its title takes no `!`. Until the user says otherwise.

Agent contracts are numbered rules with a why, each binding the agent in one area: Blueprint's code, a piece of the repo's tooling, or its work with the user. They add to the agent's usual way of working and to any personal configuration it runs with, and win where they disagree. Where a rule departs from a practice the agent might otherwise follow, its **Departs from:** line names it.

Blueprint's own rules (the plugin and its records):

@agent-contracts/code.md

The repo's tooling is [caliper](https://github.com/dima-lurie/caliper), at the version `.caliper.toml` pins, run by the caliper plugin (installed from the workbench marketplace) or with `uvx`; `caliper repo setup` writes the files below and most of `.githooks/` and `.github/`. The rules of the repo's tooling, a file for each piece that has rules of its own (the hygiene piece has none yet), and the agreements between agent and user:

@agent-contracts/core.md
@agent-contracts/issues.md
@agent-contracts/releases.md
@agent-contracts/gate.md
@agent-contracts/agreements.md

Read on demand:
- `agent-contracts/issue-forms.md` — before filing or editing an issue.
