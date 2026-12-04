#!/bin/sh
# Claude Code runs this at the start of a session: it warns that this release of Blueprint is not usable yet (#196 removes it).
# It runs every session, so it needs only the shell and POSIX tools (dirname, awk): no uv, no Python, no network.
# The version is read from the manifest on every run, its one home, so a release needs no edit here.
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

# The top-level "version" of the manifest, never one nested in another object, however the file is laid out.
# Only a plain version string is taken, so it needs no escaping in the JSON below; anything else reads as none.
version=$(awk '
  { text = text $0 "\n" }
  END {
    n = length(text); depth = 0; state = ""; key = ""; found = ""
    for (i = 1; i <= n; i++) {
      c = substr(text, i, 1)
      if (c == "\"") {
        s = ""
        for (i++; i <= n; i++) {
          c = substr(text, i, 1)
          if (c == "\\") { s = s c substr(text, i + 1, 1); i++; continue }
          if (c == "\"") break
          s = s c
        }
        if (depth == 1 && state == "key") { key = s; state = "colon" }
        else if (depth == 1 && state == "value") { if (key == "version") found = s; state = "next" }
        continue
      }
      if (c == "{" || c == "[") {
        if (depth == 1 && state == "value") { if (key == "version") found = ""; state = "next" }
        depth++
        if (depth == 1) state = "key"
        continue
      }
      if (c == "}" || c == "]") { depth--; continue }
      if (depth != 1) continue
      if (c == ":" && state == "colon") state = "value"
      else if (c == ",") state = "key"
      else if (state == "value" && c !~ /[ \t\r\n]/) { if (key == "version") found = ""; state = "next" }
    }
    if (found ~ /^[0-9A-Za-z.+-]+$/) print found
  }
' "$root/.claude-plugin/plugin.json" 2>/dev/null)
release=${version:+Blueprint release $version}
release=${release:-a Blueprint release of unknown version}

warning="This is $release. It is under active development and not usable yet."
context="The plugin in this session is $release. It is under active development and not usable yet: its skills and its blueprint command are not ready for real work. The user was shown this warning when the session started."

printf '{"systemMessage": "%s", "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "%s"}}\n' \
  "$warning" "$context"
