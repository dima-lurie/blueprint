#!/usr/bin/env bash
# Start or finish work on an issue (agent-contracts/env.md E4).
#   issue.sh start <n> <slug>          linked branch <n>-<slug>, its worktree, card to In Progress;
#                                       refuses while the issue has an open PR or a branch without one,
#                                       and first removes branches of its closed PRs
#   issue.sh finish <n> [--not-planned] after the PR merged or closed: remove worktrees and branches,
#                                       close the issue with the right reason, fast-forward main
set -euo pipefail

OWNER=dima-lurie
PROJECT=3

main_dir=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
repo=$(basename "$main_dir")
worktrees_dir="$(dirname "$main_dir")/$repo-worktrees"

die() { echo "issue.sh: $*" >&2; exit 1; }
g() { git -C "$main_dir" "$@"; }

set_status() {  # <issue> <status option name>
  local fields project_id field_id option_id item_id
  fields=$(gh project field-list "$PROJECT" --owner "$OWNER" --format json)
  project_id=$(gh project view "$PROJECT" --owner "$OWNER" --format json --jq .id)
  field_id=$(jq -r '.fields[] | select(.name == "Status") | .id' <<<"$fields")
  option_id=$(jq -r --arg s "$2" '.fields[] | select(.name == "Status") | .options[] | select(.name == $s) | .id' <<<"$fields")
  item_id=$(gh project item-list "$PROJECT" --owner "$OWNER" --limit 500 --format json \
    --jq ".items[] | select(.content.type == \"Issue\" and .content.number == $1) | .id")
  [[ -n $item_id ]] || die "issue #$1 is not on project $PROJECT"
  gh project item-edit --project-id "$project_id" --id "$item_id" \
    --field-id "$field_id" --single-select-option-id "$option_id" >/dev/null
}

# Branches of issue <n>, local or on origin.
issue_branches() {
  g fetch -q --prune origin
  { g for-each-ref --format='%(refname:lstrip=2)' "refs/heads/$1-*"
    g for-each-ref --format='%(refname:lstrip=3)' "refs/remotes/origin/$1-*"; } | sort -u
}

# The PR of branch <b> as "number state head-oid": its open PR if any, else the latest; nothing if none.
branch_pr() {
  gh pr list --head "$1" --state all --json number,state,headRefOid \
    --jq '(map(select(.state == "OPEN")) | first) // (sort_by(.number) | last) // empty
          | "\(.number) \(.state) \(.headRefOid)"'
}

# Dies unless branch <b>'s local and remote refs are at <oid>, the head its PR <pr> recorded.
check_refs() {
  local ref
  for ref in "refs/heads/$1" "refs/remotes/origin/$1"; do
    if g show-ref -q --verify "$ref" && [[ $(g rev-parse "$ref") != "$2" ]]; then
      die "$ref is not at the head PR #$3 recorded (commits since, or a new branch reusing its name); not deleting anything (delete it by hand if abandoned)"
    fi
  done
}

# Removes branch <b>: its worktree, then the local and the remote branch.
remove_branch() {
  local wt
  wt=$(g worktree list --porcelain | awk -v ref="refs/heads/$1" \
    '/^worktree /{p=substr($0, 10)} $0 == "branch " ref {print p}')
  if [[ -n $wt ]]; then
    g worktree remove "$wt" || die "$wt has changes or untracked files; clean it and rerun"
    echo "removed worktree $wt"
  fi
  if g show-ref -q --verify "refs/heads/$1"; then
    g branch -q -D "$1"
    echo "deleted local branch $1"
  fi
  if g show-ref -q --verify "refs/remotes/origin/$1"; then
    g push -q origin --delete "$1"
    echo "deleted remote branch $1"
  fi
}

# An issue has one branch in progress and at most one open PR (E1). Branches of closed or
# merged PRs are removed first; every check runs before anything is deleted.
start() {
  local n=$1 slug=$2 branch path open branches b pr num pr_state oid stale=""
  branch="$n-$slug"
  path="$worktrees_dir/$repo-$branch"
  [[ $(gh issue view "$n" --json state --jq .state) == OPEN ]] || die "issue #$n is not open"
  open=$(gh pr list --state open --limit 200 --json number,closingIssuesReferences \
    --jq "[.[] | select(any(.closingIssuesReferences[]; .number == $n)) | \"#\(.number)\"] | join(\", \")")
  [[ -z $open ]] || die "issue #$n already has open PR $open; continue in its worktree"
  branches=$(issue_branches "$n")
  for b in $branches; do
    pr=$(branch_pr "$b")
    [[ -n $pr ]] || die "branch $b has no PR yet; continue in it, or delete it by hand"
    read -r num pr_state oid <<<"$pr"
    [[ $pr_state != OPEN ]] || die "branch $b has open PR #$num; continue in its worktree"
    check_refs "$b" "$oid" "$num"
    stale="$stale $b"
  done
  for b in $stale; do remove_branch "$b"; done
  [[ -e $path ]] && die "$path already exists"
  gh issue develop "$n" --name "$branch" --base main >/dev/null
  g fetch -q origin "$branch"
  mkdir -p "$worktrees_dir"
  g worktree add -q "$path" "$branch"
  set_status "$n" "In Progress"
  echo "issue #$n: branch $branch, worktree $path, status In Progress"
}

# Stops at the first problem, before deleting anything: every branch is checked against
# its merged or closed PR, and the close reason against the issue, then worktrees and
# branches are removed.
finish() {
  local n=$1 reason=$2 branches b pr num pr_state oid state got merged=0
  branches=$(issue_branches "$n")
  for b in $branches; do
    pr=$(branch_pr "$b")
    [[ -n $pr ]] || die "branch $b has no PR; not deleting anything (delete it by hand if abandoned)"
    read -r num pr_state oid <<<"$pr"
    [[ $pr_state != OPEN ]] || die "branch $b has open PR #$num; merge or close it first"
    check_refs "$b" "$oid" "$num"
    if [[ $pr_state == MERGED ]]; then merged=$((merged + 1)); fi
  done
  state=$(gh issue view "$n" --json state,stateReason --jq '.state + " " + .stateReason')
  got=${state#* }
  if [[ $state == OPEN* && $reason == completed && $merged -eq 0 ]]; then
    die "issue #$n has no merged branch; pass --not-planned to close it unmerged"
  fi

  for b in $branches; do remove_branch "$b"; done

  # Merging a linked branch closes its issue as completed, whatever was intended;
  # that is the one closed state rewritten. Other close reasons set by hand are kept.
  if [[ $state == OPEN* ]]; then
    gh issue close "$n" --reason "$reason" >/dev/null
  elif [[ $got == COMPLETED && $reason == "not planned" ]]; then
    gh issue reopen "$n" >/dev/null
    gh issue close "$n" --reason "$reason" >/dev/null
  fi
  echo "issue #$n: $(gh issue view "$n" --json state,stateReason --jq '.state + " " + .stateReason')"

  if [[ $(g branch --show-current) == main ]]; then
    g merge -q --ff-only origin/main || echo "issue.sh: could not fast-forward main in $main_dir" >&2
  fi
}

case ${1:-} in
  start)
    [[ $# -eq 3 ]] || die "usage: issue.sh start <n> <slug>"
    [[ $2 =~ ^[0-9]+$ ]] || die "issue number must be digits: $2"
    [[ $3 =~ ^[a-z0-9][a-z0-9-]*$ ]] || die "slug must be lowercase letters, digits and dashes: $3"
    start "$2" "$3" ;;
  finish)
    [[ $# -eq 2 || ( $# -eq 3 && $3 == --not-planned ) ]] || die "usage: issue.sh finish <n> [--not-planned]"
    [[ $2 =~ ^[0-9]+$ ]] || die "issue number must be digits: $2"
    finish "$2" "$([[ ${3:-} == --not-planned ]] && echo "not planned" || echo completed)" ;;
  *)
    die "usage: issue.sh start <n> <slug> | finish <n> [--not-planned]" ;;
esac
