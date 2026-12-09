#!/bin/sh
# Claude Code runs this before an Edit or Write. It denies one that would change a file of a Blueprint record, and
# names the blueprint command to use instead: records change only through it. Any other file is left alone, and so
# is a call it cannot read, so a fault here never stops work on other files.
# Like every hook, it needs only the shell and POSIX tools: no uv, no Python.

# From the JSON on standard input: tool_input.file_path, made absolute against cwd, with . and .. taken out.
# A path that holds an escape other than \" \\ \/ (a control character) reads as none.
path=$(awk '
  { text = text $0 "\n" }
  END {
    n = length(text); depth = 0
    for (i = 1; i <= n; i++) {
      c = substr(text, i, 1)
      if (c == "\"") {
        s = ""; bad = 0
        for (i++; i <= n; i++) {
          c = substr(text, i, 1)
          if (c == "\\") {
            i++; e = substr(text, i, 1)
            if (e == "\"" || e == "\\" || e == "/") s = s e; else bad = 1
            continue
          }
          if (c == "\"") break
          s = s c
        }
        if (kind[depth] != "{") continue
        if (state[depth] == "key") { key[depth] = s; state[depth] = "colon" }
        else if (state[depth] == "value") {
          name = key[1]
          for (d = 2; d <= depth; d++) name = name "." key[d]
          value[name] = bad ? "" : s
          state[depth] = "next"
        }
        continue
      }
      if (c == "{" || c == "[") {
        if (kind[depth] == "{" && state[depth] == "value") state[depth] = "next"
        depth++; kind[depth] = c; key[depth] = "\001"
        state[depth] = c == "{" ? "key" : "item"
        continue
      }
      if (c == "}" || c == "]") { depth--; continue }
      if (kind[depth] != "{") continue
      if (c == ":" && state[depth] == "colon") state[depth] = "value"
      else if (c == ",") state[depth] = "key"
      else if (state[depth] == "value" && c !~ /[ \t\r\n]/) state[depth] = "next"
    }
    file = value["tool_input.file_path"]
    if (file == "") exit
    if (substr(file, 1, 1) != "/") {
      if (substr(value["cwd"], 1, 1) != "/") exit
      file = value["cwd"] "/" file
    }
    parts = split(file, part, "/"); kept = 0
    for (p = 1; p <= parts; p++) {
      if (part[p] == "" || part[p] == ".") continue
      if (part[p] == "..") { if (kept > 0) kept--; continue }
      out[++kept] = part[p]
    }
    if (kept == 0) exit
    file = ""
    for (p = 1; p <= kept; p++) file = file "/" out[p]
    print file
  }
')
[ -n "$path" ] || exit 0
name=${path##*/}
folder=${path%/*}

# The folder as the file system has it, symlinks resolved, from the deepest part of it that exists.
missing=""
while [ -n "$folder" ] && [ ! -d "$folder" ]; do
  missing="/${folder##*/}$missing"
  folder=${folder%/*}
done
folder=$(CDPATH= cd -P -- "${folder:-/}" 2>/dev/null && pwd) || exit 0
[ "$folder" = / ] && folder=""
folder="$folder$missing"

# The repository is the first folder above the file that holds .git, and its records are beneath blueprint/.
root=$folder
while [ ! -e "$root/.git" ]; do
  [ -z "$root" ] && exit 0
  root=${root%/*}
done
case "$folder/" in
  "$root/blueprint/"*) ;;
  *) exit 0 ;;
esac

# A file of a record: record.json itself, or any file in a folder that holds one.
[ "$name" = record.json ] || [ -f "$folder/record.json" ] || exit 0

reason="This file belongs to a Blueprint record, and records change only through the blueprint command, never by editing their files. Use blueprint unit create <record> --kind <D|C|R> for a new unit, blueprint unit revise <record> --unit <number> to change one, blueprint outline revise <record> for the outline, or blueprint record create --under <record> for a new record, each with JSON on standard input; then run blueprint record validate <record>. The skill blueprint:records says how. If a reply says a file has to be repaired by hand, tell the user: that repair is theirs."

printf '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "%s"}}\n' "$reason"
