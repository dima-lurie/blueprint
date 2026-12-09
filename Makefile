# The dev environment (agent-contracts/env.md E2). The repo's commands run through dev, not make.
#   make setup   once per machine: links dev into ~/.local/bin and points git at .githooks/. A second run changes nothing.

BIN := $(HOME)/.local/bin
MAIN := $(shell dirname "$$(git rev-parse --path-format=absolute --git-common-dir)")

.PHONY: setup
setup:
	@command -v uv >/dev/null 2>&1 || { echo "uv is not installed: install it (https://docs.astral.sh/uv/), then rerun" >&2; exit 1; }
	@mkdir -p "$(BIN)"
	@if [ -L "$(BIN)/dev" ] && [ "$$(readlink "$(BIN)/dev")" = "$(MAIN)/dev" ]; then \
	  echo "dev: $(BIN)/dev already links to $(MAIN)/dev"; \
	elif [ -e "$(BIN)/dev" ] || [ -L "$(BIN)/dev" ]; then \
	  echo "$(BIN)/dev exists and is not a link to $(MAIN)/dev: look at what it is, remove it if it may go, then rerun" >&2; exit 1; \
	else \
	  ln -s "$(MAIN)/dev" "$(BIN)/dev" && echo "dev: linked $(BIN)/dev to $(MAIN)/dev"; \
	fi
	@git config core.hooksPath .githooks && echo "git: hooks in .githooks/"
	@case ":$$PATH:" in *":$(BIN):"*) ;; *) echo "add $(BIN) to PATH in your shell's profile, then open a new shell" ;; esac
