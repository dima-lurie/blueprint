# The dev environment (agent-contracts/core.md E2). The repo's commands run through caliper, not make.
#   make setup   once per clone: points git at .githooks/ and, when ~/.local/bin holds no working caliper, links this
#                clone's caliper there, replacing a broken link. A second run changes nothing. A step that fails
#                stops it, saying which.

BIN := $(HOME)/.local/bin

.PHONY: setup
setup:
	@fail() { echo "make setup failed: $$1" >&2; exit 1; }; \
	command -v uv >/dev/null 2>&1 || fail "uv is not installed: install it (https://docs.astral.sh/uv/), then rerun"; \
	common=$$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || fail "$(CURDIR) is not in a git clone"; \
	main=$$(dirname "$$common"); \
	[ -f "$$main/caliper" ] || fail "$$main/caliper does not exist: pull main into $$main, then rerun"; \
	git config core.hooksPath .githooks || fail "could not point git at .githooks/"; \
	echo "git: hooks in .githooks/"; \
	if [ -e "$(BIN)/caliper" ]; then \
	  echo "caliper: $(BIN)/caliper is already there, left as it is"; \
	elif [ -L "$(BIN)/caliper" ]; then \
	  gone=$$(readlink "$(BIN)/caliper"); \
	  ln -sfn "$$main/caliper" "$(BIN)/caliper" || fail "could not replace the broken link $(BIN)/caliper"; \
	  echo "caliper: replaced the broken link $(BIN)/caliper, to $$gone, with a link to $$main/caliper"; \
	else \
	  mkdir -p "$(BIN)" && ln -s "$$main/caliper" "$(BIN)/caliper" || fail "could not link $(BIN)/caliper"; \
	  echo "caliper: linked $(BIN)/caliper to $$main/caliper"; \
	fi; \
	case ":$$PATH:" in *":$(BIN):"*) ;; *) echo "add $(BIN) to PATH in your shell's profile, then open a new shell" ;; esac
