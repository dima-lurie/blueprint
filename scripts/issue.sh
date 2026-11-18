#!/usr/bin/env bash
# Start or finish work on an issue (agent-contracts/env.md E4).
#   issue.sh start <n> <slug>          linked branch <n>-<slug>, its worktree, card to In Progress
#   issue.sh finish <n> [--not-planned] after merge: remove worktree and branches, close the issue
#                                       with the right reason, fast-forward main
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

start() {
  local n=$1 slug=$2 branch path
  branch="$n-$slug"
  path="$worktrees_dir/$repo-$branch"
  [[ $(gh issue view "$n" --json state --jq .state) == OPEN ]] || die "issue #$n is not open"
  g fetch -q origin
  g show-ref -q --verify "refs/remotes/origin/$branch" && die "branch $branch already exists"
  [[ -e $path ]] && die "$path already exists"
  gh issue develop "$n" --name "$branch" --base main >/dev/null
  g fetch -q origin "$branch"
  mkdir -p "$worktrees_dir"
  g worktree add -q "$path" "$branch"
  set_status "$n" "In Progress"
  echo "issue #$n: branch $branch, worktree $path, status In Progress"
}

# Stops at the first problem, before deleting anything: every branch is checked
# against its merged PR first, then worktrees and branches are removed.
finish() {
  local n=$1 reason=$2 branches b ref pr pr_oid wt state got merged=0
  g fetch -q --prune origin
  branches=$( { g for-each-ref --format='%(refname:lstrip=2)' "refs/heads/$n-*"
                g for-each-ref --format='%(refname:lstrip=3)' "refs/remotes/origin/$n-*"; } | sort -u)

  for b in $branches; do
    pr=$(gh pr list --head "$b" --state merged --json number,headRefOid --jq '.[0] // empty')
    [[ -n $pr ]] || die "branch $b has no merged PR; not deleting anything (delete it by hand if abandoned)"
    pr_oid=$(jq -r .headRefOid <<<"$pr")
    for ref in "refs/heads/$b" "refs/remotes/origin/$b"; do
      if g show-ref -q --verify "$ref"; then
        [[ $(g rev-parse "$ref") == "$pr_oid" ]] \
          || die "$ref differs from what PR #$(jq -r .number <<<"$pr") merged; not deleting anything"
      fi
    done
    merged=$((merged + 1))
  done

  for b in $branches; do
    wt=$(g worktree list --porcelain | awk -v ref="refs/heads/$b" \
      '/^worktree /{p=substr($0, 10)} $0 == "branch " ref {print p}')
    if [[ -n $wt ]]; then
      g worktree remove "$wt" || die "$wt has changes or untracked files; clean it and rerun"
      echo "removed worktree $wt"
    fi
    if g show-ref -q --verify "refs/heads/$b"; then
      g branch -q -D "$b"
      echo "deleted local branch $b"
    fi
    if g show-ref -q --verify "refs/remotes/origin/$b"; then
      g push -q origin --delete "$b"
      echo "deleted remote branch $b"
    fi
  done

  # Merging a linked branch closes its issue as completed, whatever was intended;
  # that is the one closed state rewritten. Other close reasons set by hand are kept.
  state=$(gh issue view "$n" --json state,stateReason --jq '.state + " " + .stateReason')
  got=${state#* }
  if [[ $state == OPEN* ]]; then
    [[ $reason == completed && $merged -eq 0 ]] \
      && die "issue #$n has no merged branch; pass --not-planned to close it unmerged"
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
