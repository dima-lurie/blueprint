# The dev environment (agent-contracts/env.md E2). The repo's commands run through tend, not make.
#   make setup   once per machine: links tend into ~/.local/bin and points git at .githooks/. A second run changes nothing.

BIN := $(HOME)/.local/bin
MAIN := $(shell dirname "$$(git rev-parse --path-format=absolute --git-common-dir)")

.PHONY: setup
setup:
	@command -v uv >/dev/null 2>&1 || { echo "uv is not installed: install it (https://docs.astral.sh/uv/), then rerun" >&2; exit 1; }
	@mkdir -p "$(BIN)"
	@if [ -L "$(BIN)/tend" ] && [ "$$(readlink "$(BIN)/tend")" = "$(MAIN)/tend" ]; then \
	  echo "tend: $(BIN)/tend already links to $(MAIN)/tend"; \
	elif [ -e "$(BIN)/tend" ] || [ -L "$(BIN)/tend" ]; then \
	  echo "$(BIN)/tend exists and is not a link to $(MAIN)/tend: look at what it is, remove it if it may go, then rerun" >&2; exit 1; \
	else \
	  ln -s "$(MAIN)/tend" "$(BIN)/tend" && echo "tend: linked $(BIN)/tend to $(MAIN)/tend"; \
	fi
	@git config core.hooksPath .githooks && echo "git: hooks in .githooks/"
	@case ":$$PATH:" in *":$(BIN):"*) ;; *) echo "add $(BIN) to PATH in your shell's profile, then open a new shell" ;; esac
