# The dev environment (agent-contracts/core.md E2, gate.md C4). The repo's commands run through caliper, not make.
#   make setup   once per clone, and again when .caliper.toml pins another version: installs the caliper that
#                .caliper.toml pins, as a uv tool, and points git at .githooks/. A step that fails stops it, saying which.

.PHONY: setup
setup:
	@fail() { echo "make setup failed: $$1" >&2; exit 1; }; \
	command -v uv >/dev/null 2>&1 || fail "uv is not installed: install it (https://docs.astral.sh/uv/), then rerun"; \
	version=$$(uv run --no-project python -c 'import tomllib; print(tomllib.load(open(".caliper.toml", "rb"))["caliper"]["version"])') \
	  || fail "could not read [caliper] version from .caliper.toml"; \
	uv tool install --force "git+https://github.com/dima-lurie/caliper@caliper--v$$version" \
	  || fail "could not install caliper $$version"; \
	command -v caliper >/dev/null 2>&1 || echo "caliper is installed but not on the PATH: run uv tool update-shell, then open a new shell"; \
	echo "caliper: $$version installed"; \
	git config core.hooksPath .githooks || fail "could not point git at .githooks/"; \
	echo "git: hooks in .githooks/"
