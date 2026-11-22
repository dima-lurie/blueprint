# Sourced by the hooks. Every tool runs on the repo's own config only, exactly as in CI.
set -e
cd "$(git rev-parse --show-toplevel)"
# An empty config home: no user-level ruff, ty or uv config (ty would merge ~/.config/ty/ty.toml).
XDG_CONFIG_HOME=$(mktemp -d)
export XDG_CONFIG_HOME
trap 'rm -rf "$XDG_CONFIG_HOME"' EXIT
# No local pytest options, and no live Claude Code test (run that by hand, C3).
unset PYTEST_ADDOPTS BLUEPRINT_LIVE
