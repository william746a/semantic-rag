#!/bin/bash
# Make a remote (Claude Code on the web) container able to run `make lint` and
# `make test` without a manual install step. Idempotent and non-interactive.
#
# Deliberately does NOT install the `st` extra: sentence-transformers pulls torch
# (~3 min, ~2.5GB) and `all-MiniLM-L6-v2` cannot be downloaded when huggingface.co is
# blocked by the environment's egress policy, so the install would buy nothing. Runs
# here therefore use the deterministic hashing embedder (DECISIONS T003) and are NOT
# comparable to the published MiniLM numbers in ROADMAP.md / FINDINGS.md.
# To opt in anyway (e.g. after allowing huggingface.co): SEMRAG_INSTALL_ST=1.
set -euo pipefail

if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}"

python3 -m pip install --quiet --disable-pip-version-check -e ".[dev]"

if [ "${SEMRAG_INSTALL_ST:-}" = "1" ]; then
  python3 -m pip install --quiet --disable-pip-version-check -e ".[st]"
fi

# The conda-base hazard from ROADMAP section 7: an editable `semrag` pointing at a
# different checkout silently wins. Fail loudly here rather than in a measurement.
python3 - <<'PY'
import pathlib
import semrag

here = pathlib.Path.cwd().resolve()
found = pathlib.Path(semrag.__file__).resolve()
if here not in found.parents:
    raise SystemExit(f"semrag resolves to {found}, not this checkout ({here})")
print(f"semrag ok: {found}")
PY
