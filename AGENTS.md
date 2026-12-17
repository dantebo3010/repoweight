# AGENTS.md

Notes for AI coding agents working on this repo.

- Python 3.10+, no runtime dependencies. Do not add any.
- Install: `pip install -e ".[dev]"`. Test: `pytest -q`. Lint: `ruff check . && ruff format --check .`
- Source lives in `src/repoweight/`; tests mirror module names in `tests/`.
- Paths inside the tool are always POSIX-style and relative to the repo root.
- Keep the HTML report self-contained: no CDNs, no external fonts, no build step.
- Run `repoweight .` on this repo to see the files that matter.
