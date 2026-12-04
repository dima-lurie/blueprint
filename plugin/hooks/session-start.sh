#!/bin/sh
# Claude Code runs this at the start of a session: it warns that this release of Blueprint is not usable yet (#196 removes it).
# It runs every session, so it needs only sh and sed: no uv, no Python, no network.
# The version is read from the manifest on every run, its one home, so a release needs no edit here.
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)

# Only a plain version string is taken, so it needs no escaping in the JSON below.
version=$(sed -n 's/.*"version"[[:space:]]*:[[:space:]]*"\([0-9A-Za-z.+-]*\)".*/\1/p' \
  "$root/.claude-plugin/plugin.json" 2>/dev/null | head -n 1)
release=${version:+Blueprint release $version}
release=${release:-a Blueprint release of unknown version}

warning="This is $release. It is under active development and not usable yet."
context="The plugin in this session is $release. It is under active development and not usable yet: its skills and its blueprint command are not ready for real work. The user was shown this warning when the session started."

printf '{"systemMessage": "%s", "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "%s"}}\n' \
  "$warning" "$context"
