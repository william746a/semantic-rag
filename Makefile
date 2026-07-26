.PHONY: install install-st lint format test eval compare ablate report ingest notebook clean

# Base install (deterministic hashing embedder; no torch). Uses uv if present, else pip.
install:
	uv sync --group dev 2>/dev/null || python3 -m pip install -e ".[dev]"

# Add real local sentence-transformers embeddings (pulls torch).
install-st:
	uv pip install -e ".[st]" 2>/dev/null || python3 -m pip install -e ".[st]"

lint:
	ruff check .
	mypy src

format:
	ruff format .
	ruff check --fix .

test:
	pytest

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
