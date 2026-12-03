# Bootstrap ledger

Where each numbered decision of `notes/design-log.md` went ([issue 51](https://github.com/dima-lurie/blueprint/issues/51)). Temporary: it is removed with the log.

A row is empty until its decision is placed. A decision may be held by units of several records; one that is left out says why.

| Decision | Title | Where it went |
|---|---|---|
| 1 | Unified system |  |
| 2 | Claude Code plugin only |  |
| 3 | One record, many targets |  |
| 4 | Ownership split — one fact, one home, across systems |  |
| 5 | Conflicts are typed |  |
| 6 | Every record item needs proof |  |
| 7 | Record ≠ test suite |  |
| 8 | Item lifecycle |  |
| 9 | Anchors = pointer + fingerprint |  |
| 10 | Proofs are anchored too |  |
| 11 | Labels in the record, ranges in a lockfile |  |
| 12 | Four-step lifecycle, one skill per step |  |
| 13 | Design keeps a brief |  |
| 14 | The record holds current state; git holds history |  |
| 15 | The record is made of units | For the system record ([issue 165](https://github.com/dima-lurie/blueprint/issues/165)): what a unit is, and what standalone means. judge:D002 names the rule and does not define it |
| 16 | The record is pure | For the system record ([issue 165](https://github.com/dima-lurie/blueprint/issues/165)): what pure means. judge:D002 names the rule and does not define it |
| 17 | Anything verified goes through the CLI |  |
| 18 | Units get their final form during design |  |
| 19 | Inside a design session a unit is simply replaced |  |
| 20 | `design` owns meaning; `build` only places units |  |
| 21 | The build step runs two agents |  |
| 22 | Unit ids are `D003.01`: kind, number, revision |  |
| 23 | Ids stay small; what can change sits beside them |  |
| 24 | The brief lives in the issue's worktree, git-ignored |  |
| 25 | A unit has three written fields |  |
| 26 | The agent asks the CLI for the schema, then writes through it |  |
| 27 | How the write calls behave |  |
| 28 | A skill starts with one CLI call that returns its contract |  |
| 29 | An internal error asks the user to report it |  |
| 30 | The CLI is stateless; the stage is worked out from the files |  |
| 31 | The record is a schema'd data file, not Markdown |  |
| 32 | A record is a folder of JSON: one file per unit, plus `record.json` |  |
| 33 | Record types are lists of required topics, held in the CLI |  |
| 34 | A system is a record type whose parts are other records |  |
| 35 | A design session runs in six beats |  |
| 36 | Each discussion point is put as three options with a recommendation |  |
| 37 | Exploring is required |  |
| 38 | Past decisions are read from git on demand |  |
| 39 | Records live in the repo of the code they describe |  |
| 40 | One flow; the CLI decides when a change takes the short path |  |
| 41 | A workflow is a graph in the CLI; each step is its own instruction file |  |
| 42 | The session folder holds the brief and a log |  |
| 43 | A step's definition of done lives in the CLI's graph |  |
| 44 | The workflow graph stays simple |  |
| 45 | The user approves the whole set of units at close; the CLI does not police confirmation |  |
| 46 | A record change and its implementation land in one PR |  |
| 47 | A unit lands with whatever implements it; a unit with nothing to implement lands on its own |  |
| 48 | A required number stays in a unit; a measured number does not | For the system record ([issue 165](https://github.com/dima-lurie/blueprint/issues/165)): a required number against a measured one. judge:D002 names the rule and does not define it |
| 49 | Unit numbers are protected by a counter in the record and a PR check |  |
| 50 | A small model judges each unit against the rules code cannot check | judge: D001 to D007, C001, R001, R002. Still to place: that the skill starts the judge on a write, for the design skill's record ([issue 163](https://github.com/dima-lurie/blueprint/issues/163)); that the CLI never starts a model and is what hands out the rules, for the CLI's record ([issue 164](https://github.com/dima-lurie/blueprint/issues/164)); what each rule means (decisions 15, 16, 48 and 64), for the system record |
| 51 | The judge runs on every unit write, before the unit is shown to the user | For the design skill's record ([issue 163](https://github.com/dima-lurie/blueprint/issues/163)): when the judge runs and what a failed verdict does are duties of its caller. Nothing of it is in the judge's record |
| 52 | The build step is one CLI action and one reviewer |  |
| 53 | A record is planned or built; `record.json` names its parent and components |  |
| 54 | Unit-to-code links live in a links file beside the units, owned by the CLI |  |
| 55 | Each unit has its own links file, holding everything about its implementation |  |
| 56 | A unit stores no commit hash |  |
| 57 | Retiring a unit needs a reason, kept in the commit, and is refused while the unit is referenced |  |
| 58 | The PR check validates the result; the session log only guides | judge: the why of C001 takes its backstop, the user reading the record diff. Still to place: the rest, for the check skill's record ([issue 160](https://github.com/dima-lurie/blueprint/issues/160)) and the system record |
| 59 | A step is a lifecycle step; a beat is a node in a skill's workflow; arrows may point backwards |  |
| 60 | The record is JSON because the CLI owns its structure; the user reviews it as plain text |  |
| 61 | A record has one or more types; a type is a list of required topics |  |
| 62 | A skill calls the CLI as a command on the path: `blueprint <command>` |  |
| 63 | A hand-off goes through files; the user starts each step, and design runs build after the user's approval |  |
| 64 | Pure means decisions stay and descriptions do not | For the system record ([issue 165](https://github.com/dima-lurie/blueprint/issues/165)): the test for pure, which is the judge's one question for it. judge:D002 names the rule and does not define it |
| 65 | Records live in `blueprint/` at the repository root, one folder per record, named by its short name |  |
| 66 | Two units of one kind in a record never share a title |  |
| 67 | A unit in a record is changed with `unit revise`, from the first version of the CLI |  |
| 68 | The kind of a new unit is a flag holding its letter: `unit create auth --kind D` |  |
| 69 | Units leave the CLI as JSON; another format is asked for with `--format` |  |
| 70 | `of` names a unit in the same record, and the write checks that it is there |  |
| 71 | A unit file holds its whole id and its written fields, and is checked every time it is read |  |
| 72 | A tree of units is made with `of`, and the id never shows it |  |
| 73 | The plain-text format: a heading for the record, then its units as a tree |  |
| 74 | A faulty unit file never blocks the record: it is named beside the units that are sound, and repaired through the CLI |  |
| 75 | The CLI trims every prose field it takes |  |
| 76 | A design discussion sorts its decisions: a critical one is put to the user before any option, the rest are delegated |  |
| 77 | Topics are one shared list, and a type picks from it |  |
| 78 | The schema gives the structure; `record show` gives the record's requirements |  |
| 79 | A topic has sections: a type requires some, and a record declares its own |  |
| 80 | `record schema` lists the types briefly; `--type` adds the detail of the types named |  |
| 81 | Seven topics; the narrower questions are required sections |  |
| 82 | A record's own sections and its not-applicable marks are kept in `outline.json`, written whole |  |
| 83 | A unit sits in one place in the outline, and a unit with `of` sits where its parent does |  |
| 84 | A record is shown by its outline, gaps first; no priority is stored |  |
| 85 | The smaller choices of the outline |  |
| 86 | The reply of `record schema`: every type with its description, and the detail of the types named |  |
| 87 | The layout of `outline.json`: `declared_sections` and `not_applicable`, each entry naming its place by `topic` and `section` |  |
| 88 | `outline revise` holds the units only to what it changes |  |
| 89 | The reply of `record show` by outline |  |
| 90 | Work that outgrows its issue is split into sub-issues, one PR each |  |
| 91 | The smaller choices of the split |  |
| 92 | Validating a broken record succeeds; the faults are one flat list |  |
| 93 | `record validate` without a name checks every record and returns a summary |  |
| 94 | Validation holds `parent` to what `record create` checks, and nothing else between records |  |
| 95 | The smaller choices of `record validate` |  |
| 96 | A unit's file stays named by its number; the store is read through the CLI |  |
| 97 | A reply says `ok`, `partial` or `failed` |  |
| 98 | The smaller choices of the reply's status |  |
| 99 | A writing command of `scripts/issue.py` is a list of steps |  |
| 100 | The smaller choices of the steps |  |
| 101 | An issue is In Review when the AI review of its PR is done, and `scripts/issue.py` moves it |  |
| 102 | The smaller choices of `ready` and `draft` |  |
| 103 | The bootstrap writes eight records, one sub-issue each, the smallest first | The component list and the short names are in the records' own files. The rest is left out: it says how the bootstrap was run, and the bootstrap ends |
