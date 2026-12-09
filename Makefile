# The dev environment (agent-contracts/core.md E2). The repo's commands run through tend, not make.
#   make setup   once per clone: points git at .githooks/ and, when ~/.local/bin holds no working tend, links this
#                clone's tend there, replacing a broken link. A second run changes nothing. A step that fails
#                stops it, saying which.

BIN := $(HOME)/.local/bin

.PHONY: setup
setup:
	@fail() { echo "make setup failed: $$1" >&2; exit 1; }; \
	command -v uv >/dev/null 2>&1 || fail "uv is not installed: install it (https://docs.astral.sh/uv/), then rerun"; \
	common=$$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || fail "$(CURDIR) is not in a git clone"; \
	main=$$(dirname "$$common"); \
	[ -f "$$main/tend" ] || fail "$$main/tend does not exist: pull main into $$main, then rerun"; \
	git config core.hooksPath .githooks || fail "could not point git at .githooks/"; \
	echo "git: hooks in .githooks/"; \
	if [ -e "$(BIN)/tend" ]; then \
	  echo "tend: $(BIN)/tend is already there, left as it is"; \
	elif [ -L "$(BIN)/tend" ]; then \
	  gone=$$(readlink "$(BIN)/tend"); \
	  ln -sfn "$$main/tend" "$(BIN)/tend" || fail "could not replace the broken link $(BIN)/tend"; \
	  echo "tend: replaced the broken link $(BIN)/tend, to $$gone, with a link to $$main/tend"; \
	else \
	  mkdir -p "$(BIN)" && ln -s "$$main/tend" "$(BIN)/tend" || fail "could not link $(BIN)/tend"; \
	  echo "tend: linked $(BIN)/tend to $$main/tend"; \
	fi; \
	case ":$$PATH:" in *":$(BIN):"*) ;; *) echo "add $(BIN) to PATH in your shell's profile, then open a new shell" ;; esac
