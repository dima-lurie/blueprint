# Contract: agent ↔ environment

The repo, GitHub and the tools the agent runs. Each rule: claim, why, and how it is enforced.

## E1. Every change starts from an issue and lands through a reviewed PR

- All work starts from an issue; with none yet, file one first (E3). The branch is created with `gh issue develop <n>` and named `<issue#>-<slug>`.
- An issue has at most one open PR at a time.
- Nothing is committed to `main` directly.
- **Why:** the PR review is where the user catches what agents write to the repo; every branch traces back to the issue that asked for it; two open PRs for one issue split its review and race to close it.
- **Overrides global:** `dev/dima/` branch prefix.
- **Enforced by:** PR-only `main` — repo ruleset `protect-main`. Issue-first and one open PR — the check `issue-link` (`.github/workflows/issue-link.yml`), required by `protect-main`: a PR merges only from branch `<n>-<slug>`, linked to open issue `n`, with no other open PR linked to it. The check runs as it is on `main` (`pull_request_target`), so a PR cannot edit its own check; `.github/workflows/issue-recheck.yml` reruns it on an issue's open PRs when one of them closes or the issue closes or reopens. A branch with no PR is not caught; it cannot reach `main`. Two PRs opened within seconds of each other can both pass.

## E2. Standard tools are used directly; scripts exist for multi-step sequences

- git and gh are run as-is. Contracts state only the project-specific parts (labels, project, form headings).
- A sequence of several steps that must run in order — starting or finishing work on an issue — gets one script, so no step is skipped.
- Scripts are Python, stdlib only, with inline script metadata so `uv run scripts/<name>.py` does not install the dev tools first, and tested with pytest (`uv run pytest`) against a temporary git repo and a fake GitHub. A script prints one JSON object; a refusal is `{"ok": false, "error", "message", "hint"}`.
- **Why:** the agent already knows standard tools, so a wrapper adds names to learn without adding knowledge. Skipped steps are what actually fails. A script's refusal and cleanup paths are proven by tests, not by throwaway issues and PRs on GitHub.
- **Overrides global:** check for / prefer Makefile targets.
- **Enforced by:** `scripts/issue.py` runs the start/finish sequence (E4); using it is judgement. The check `tests` (`.github/workflows/tests.yml`: ruff, ty and pytest), required by `protect-main` on PRs and run again on each commit to `main` (C4). It runs the PR's own copy of the workflow (`pull_request`), so unlike `issue-link` a PR can weaken it; the review catches that.

## E3. Work is tracked as issues on the Blueprint project

- Project: https://github.com/users/dima-lurie/projects/3, linked to the repo. File issues with `--project Blueprint`; PRs are not added.
- **Why:** the issue is the frozen ask; the project holds status, priority and size, so those facts have one home.
- **Enforced by:** nothing (convention).

## E4. Each issue is worked in its own worktree, started and finished by `scripts/issue.py`

- `uv run scripts/issue.py start <n> <slug>` creates the linked branch `<n>-<slug>`, its worktree at `../blueprint-worktrees/blueprint-<n>-<slug>`, points git at the hooks in `.githooks/` (C4), and moves the issue to In Progress. It refuses while the issue has an open PR or a branch without a PR, or has sub-issues (E9), and first removes the branches and worktrees of its PRs that were closed or merged.
- After the PR merges or is closed, `uv run scripts/issue.py finish <n> [--not-planned]`, run from the main checkout, first fast-forwards `main` when it is checked out there, and reruns itself once if that changed the script; then it removes the worktrees and branches (a remote branch GitHub already deleted counts as removed) and closes the issue with the right reason. It refuses an issue with open sub-issues, and closes the parents whose last open sub-issue it finished (E9). Merging a linked branch closes the issue as completed regardless; `--not-planned` rewrites that, and other close reasons set by hand are kept.
- `start` leaves a claim on the issue: one comment with the time it started and the session's id (`CLAUDE_CODE_SESSION_ID`). It refuses outside a Claude Code session, and refuses an issue another session holds, naming the holder and how to take it over. `finish` marks the claim finished.
- Only issues and comments by people with write access to the repo count: a claim is a comment by someone whose author association is OWNER, MEMBER or COLLABORATOR, and anyone else's comment is never read as one, well-formed or not.
- A claim's holder is **active** when a Claude Code session with its id runs on this machine, **dormant** when none runs but the session's transcript is here, so `claude --resume` brings it back, and **gone** when this machine has no transcript of it. The script reads this from Claude Code's own files, which are not documented, from the version `CLAUDE_MIN_VERSION` in `issue.py` names on, and refuses with `unsupported_claude` when they are not as it reads them; it never guesses a state. Only local sessions are known.
- `uv run scripts/issue.py status <n>` reports the claim with its holder's state, and when a dormant one was last active, and, as they are now, the issue's branches, worktrees and PRs. The claim holds only what does not change; the rest is looked up.
- `uv run scripts/issue.py list` lists every open issue that has a claim or a branch, each as `status` reports it: the claim with its holder's state, and the branches, worktrees and PRs. Free issues are left out. The claims of all open issues are read in one GraphQL query.
- `uv run scripts/issue.py next` names the next issue to start (I3); it writes nothing to GitHub.
- `uv run scripts/issue.py claim <n> [--force]` moves the claim to the running session and keeps the branch and worktree. It takes over a dormant or gone holder; an active one only with `--force`, and then warns that the old session still runs. The agent runs it, and `--force` above all, only after the user says so; where it can, the holder is asked first (`claude --resume <id>`). It refuses an issue that has sub-issues (E9).
- `uv run scripts/issue.py ready <n>` hands the issue's PR to the user: it adds `pr:ai-reviewed`, marks the PR ready and moves the issue to In Review. `uv run scripts/issue.py draft <n>` takes it back: the PR returns to draft and loses the label, and the issue returns to In Progress. Both refuse an issue another session holds, and one that does not have exactly one open PR. A PR marked ready or draft in the GitHub UI moves no issue.
- An issue or sub-issue is discussed and implemented in one session, which holds its whole context; the implementation is not handed to a subagent. Reviews still go to the reviewer agent (E5). A session may go on to the next issue, such as a related sub-issue or another small one; when the next is unrelated or the session is long, the agent suggests `/clear` or `/compact` between issues, after `finish`, when it holds no claim, and the user decides.
- Each worktree has its own `.venv`: the first `uv run` of the project's tools there creates it (in practice the pre-commit hook's), and `finish` removes it with the worktree.
- GitHub deletes the remote branch on merge (repo setting); the project moves closed issues to Done.
- **Why:** each issue's work is isolated, and a finished issue leaves no stale branch, worktree or card behind. Two sessions on one issue repeat or overwrite each other's work, and a claim says whom to ask. A session that exited can still be resumed, so it is not abandoned; the state says what the script can see, and the user decides what to do with a claim that is not theirs (#98). A handoff to another model or a subagent drops the reasoning behind the plan, and its brief has to restate everything the session already knew (#47). The pre-commit hook and `.githooks/pytest` run `uv run --locked`, which syncs the `.venv` to the worktree's `uv.lock`, so worktrees sharing one `.venv` with different locks would swap tool versions under each other.
- **Overrides global:** worktrees as sibling dirs — here grouped under `../blueprint-worktrees/`; `.claude/task.md` in the worktree — the issue and PR track progress; ask before push — `start` and `finish` delete the remote branches of closed or merged PRs; the model per step (design on Fable, implementation on Opus in a fresh context or an Opus subagent) — one session does both, on the model the user picked; symlink `.venv` from the main checkout and never create one in a worktree — here each worktree has its own.
- **Enforced by:** nothing (judgement) for using the script, and for running `claim` only with the user's go-ahead. `start` refuses an issue held by another session, and `claim` an active holder without `--force` — `tests/scripts/test_issue.py`, with the states and the refusal of files it cannot read. The script deletes nothing unless every branch matches the head its merged or closed PR recorded and every worktree it would remove is clean; the branch of an issue with sub-issues needs no PR (E9). `finish` removing a worktree with its ignored `.venv` — `tests/scripts/test_issue.py`. Ignoring an outsider's claim comment — `tests/scripts/test_issue.py`. `list` reading every claim in one query — `tests/scripts/test_issue.py`. Working an issue in one session, and suggesting `/clear` or `/compact` — nothing (judgement). Each worktree having its own `.venv`, rather than a symlink — nothing (judgement).

## E5. A PR shows its progress: draft until reviewed, then labelled

- A PR opens as a draft. After the review the global rules require, once its findings are discussed and the agreed fixes pushed, the agent runs `uv run scripts/issue.py ready <n>` (E4). Ready means it waits on the user, and the issue is In Review.
- While the agent works on changes the user asked for, the PR goes back to draft (`uv run scripts/issue.py draft <n>`), and the issue to In Progress.
- When the reviewer reports, the agent checks each finding against the code and brings the findings to the user, marked confirmed, overturned or unverified, each with the action it proposes. It changes nothing until they are discussed.
- New commits (a push, or a reopen) remove `pr:ai-reviewed`. A push that holds only fixes the user approved in a findings discussion needs no new review; any other change, the user's requests included, does. Then, when the PR's diff changed after the reviewer ran, the agent lists what changed, marks each change with the U4 levels (critical, or an impact of high, medium or low) graded by what a defect in it would cost, recommends another review if any change is critical or high, and asks the user whether to run the reviewer again. It re-adds the label after the user's answer, or, when no new review is needed (approved fixes only, a merge of `main` without conflicts, a reopen with no new commits), at once; after a new review, once its findings are discussed and the agreed fixes pushed; and in every case with `ready`, which refuses until that push's run of `pr-labels.yml` has finished, because the run would remove the label again.
- A push that only merges `main` into the branch (E6) needs no review when the merge had no conflicts: what it brings in was reviewed on `main`. When it had conflicts, their resolution is a change like any other, and the bullet above applies.
- A PR that edits `agent-contracts/` gets `pr:contract-change`: its wording needs the user's approval (U2).
- PR labels start with `pr:`; issue labels are the form labels (I2).
- **Why:** the user sees at a glance which PRs wait on them, and a draft cannot be merged, so a PR does not merge before its review fixes land (#8 did). A review after every change can loop and use up the user's usage, and most small changes need none, so the user weighs the cost with the critical and high changes named. Fixes applied before the user sees the findings take the choice away from the user (retrospective of #47, recorded in #101).
- **Overrides global:** "confirm the causal chain, then apply" and "fix what is real" — findings are discussed with the user before any fix.
- **Enforced by:** GitHub refuses to merge a draft. `.github/workflows/pr-labels.yml` sets `pr:contract-change` and removes `pr:ai-reviewed` on new commits. `ready` refusing while that run is unfinished, and the issue moving with its PR — `tests/scripts/test_issue.py`. Using `ready` and `draft` in place of `gh pr ready` — nothing (judgement). Marking ready only after the review, discussing findings before fixing them, asking before a new review, and re-adding `pr:ai-reviewed` — nothing (judgement).

## E6. A pushed branch takes `main` by merging, not rebasing

- Until a branch's first commits are pushed, it may be rebased onto `main`; the branch `start` creates on GitHub has none of its own. Once they are pushed, `main` is brought in with `git fetch origin` and `git merge origin/main`, and the branch is never force-pushed.
- A PR lands on `main` as a squash merge, so the merge commits on its branch never reach `main`.
- **Why:** a rebase gives every commit a new id, so the commits that review comments, PR replies and commit messages point at drop out of the PR, and pushing it needs a force-push. A merge keeps them and resolves a conflict once.
- **Enforced by:** landing by squash — the repo allows only squash merges (repo setting). Merging rather than rebasing a pushed branch, and never force-pushing it — nothing (judgement).

## E7. Every commit and every PR title is a Conventional Commit

- The form is `<type>(<scope>)!: <subject>`. The type is one of `feat`, `fix`, `refactor`, `docs`, `test`, `ci`, `chore`. The scope is optional and lowercase. `!` marks a breaking change. A merge commit is exempt.
- History only moves forward: a change is undone by a new commit in this form that says what it puts back, never by a `Revert "…"` commit.
- `feat` and `fix` describe the plugin: what its user or caller gets. A change that ships to no one (repo scripts, workflows, contracts) is never `feat` or `fix`.
- A PR is squash-merged under its title, so the title is the commit on `main`.
- **Why:** the release reads the titles on `main` to choose the next version and to list what changed; a title in free text is read as "nothing changed".
- **Enforced by:** `.githooks/commit-msg` locally, which runs `scripts/commits.py`, on a clone where `start` has run; the check `commit-format` (`.github/workflows/commit-format.yml`), required by `protect-main`, for the title, the PR's commits, and that a `feat` or `fix` PR changes `plugin/`. Choosing the right type — nothing (judgement).

## E8. The plugin's version changes only in a release PR, made by `scripts/release.py`

- `uv run scripts/release.py` computes the next version from the titles on `main` since the last release (`fix` patch, `feat` minor, `!` minor before `1.0.0` and major after), files the release's issue and opens its PR. The agent runs it only when the user asks for a release.
- Merging that PR tags the commit `blueprint--v<version>`, moves the branch `release` to it and creates the GitHub release. Users install from `release`, never from `main`.
- **Why:** Claude Code offers an update only when the version changes, so one bump per release gives users one update, with a number that says how much changed.
- **Enforced by:** the check `commit-format` refuses a version change outside a `chore(release):` PR; `release.yml` does the tagging. Running the script only on request — nothing (judgement).

## E9. Work that outgrows its issue is split into sub-issues, one PR each

- A split issue stays open as the parent. Each piece is a sub-issue of it, filed with its form's headings (I2), in the order the pieces are built, and worked like any issue: its own branch, worktree, PR and review (E1, E4, E5). All the sub-issues are filed at the split, before the first is started.
- At the plan: when the plan lists more than three topics, or would add more than about 500 lines (tests included, lock files not), the agent proposes the split before anything is built.
- Before a PR is opened: when the work passes either mark, or its parts do not hang together, the agent asks the user whether to split it. Below that, it states the size and the topics when it reports the PR. The user decides; a large change that is simple to review, such as a rename, may stay whole.
- During design: when a decision adds something the issue's "Done when" does not cover, the agent says so in the message that settles it, and proposes where the addition goes. A separate issue, when the ask is complete without it. Sub-issues, when it belongs to the ask and the whole passes the marks above. Or the same issue, whose "Done when" the agent then edits to include it. The user decides, and the agent files what was agreed (U3).
- Work already on the parent's branch is carried into the sub-issues by content: each starts from `main`, and the agent copies its part over and writes new commits. The parent's commits are not kept, and no PR is opened from its branch.
- `scripts/issue.py` follows a split issue. `start` and `claim` refuse an issue that has sub-issues, and `finish` one whose sub-issues are still open. `next` steps into it and returns its first free sub-issue, by the sub-issues' own claims; when all of them are closed it passes over the issue and names `finish`. The `finish` of the last open sub-issue also closes the parent, as completed when one of its sub-issues was and as not planned otherwise, marks its claim finished, and removes its branch and worktree, unmerged commits included, naming the head it removed, and the remote one too when the two differ. It goes on up, so a phase closes the same way (I3); a parent already closed is passed through, and its branch and claim are cleaned up.
- **Why:** #47 began as "write, read and show units" and ended as one PR of over a thousand lines; a PR that long, or on that many topics, cannot be reviewed well. Sub-issues keep E1's one open PR per issue. GitHub links a PR to an issue only when it targets `main`, so a stack of open PRs for one issue could be neither linked nor checked. GitHub does not close a parent with its sub-issues, so `finish` does.
- **Enforced by:** the script's part — `tests/scripts/test_issue.py`. Proposing a split, asking before the PR, saying when the ask has grown, and filing all the sub-issues at the split — nothing (judgement).
