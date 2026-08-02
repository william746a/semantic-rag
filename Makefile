.PHONY: install install-st bootstrap lint format test eval compare ablate report ingest notebook clean

# Base install (deterministic hashing embedder; no torch). Uses uv if present, else pip.
install:
	uv sync --group dev 2>/dev/null || python3 -m pip install -e ".[dev]"

# Add real local sentence-transformers embeddings (pulls torch).
install-st:
	uv pip install -e ".[st]" 2>/dev/null || python3 -m pip install -e ".[st]"

# Cold-container setup: same script the SessionStart hook runs, so a local shell and a
# remote session install identically. Also asserts `semrag` resolves to THIS checkout.
bootstrap:
	CLAUDE_CODE_REMOTE=true CLAUDE_PROJECT_DIR=$(CURDIR) ./.claude/hooks/session-start.sh

# `python3 -m` on purpose: a bare `mypy`/`ruff` can resolve to an interpreter without this
# project's dependencies and report dozens of phantom import errors (ROADMAP section 7).
lint:
	python3 -m ruff check .
	python3 -m mypy src

format:
	python3 -m ruff format .
	python3 -m ruff check --fix .

test:
	python3 -m pytest

# Default eval target: baseline vs role_aware on the recruiting domain.
eval:
	semrag compare --domain recruiting baseline role_aware

compare:
	semrag compare --domain recruiting baseline role_aware

# Ablation groups (eval-design section 6): roles | confidence | join | reinforce.
ablate:
	semrag ablate roles --budget 400
	semrag ablate confidence --budget 400
	semrag ablate join
	semrag ablate reinforce

# Decision report (eval-design section 7 + temporal section 10) with LLM rungs.
report:
	semrag report --include-llm

ingest:
	semrag ingest --domain recruiting role_aware

# Launch the walkthrough notebook (needs the .[notebook] extra).
notebook:
	python3 -m pip install -e ".[notebook]" >/dev/null 2>&1 || true
	jupyter lab notebooks/experiments.ipynb

clean:
	rm -rf data/index .pytest_cache **/__pycache__
