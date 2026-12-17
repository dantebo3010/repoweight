# Contributing to repoweight

Thanks for helping. repoweight is small on purpose: plain Python 3.10+, no runtime dependencies, and a fast test suite.

## Set up

```bash
git clone https://github.com/metraflaxtech-png/repoweight && cd repoweight
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

## Where things live

| File | What it does |
| --- | --- |
| `src/repoweight/tokens.py` | the token estimator (and the optional tiktoken counter) |
| `src/repoweight/classify.py` | categories and noise rules |
| `src/repoweight/scan.py` | file discovery, weighing, aggregation, remote clones |
| `src/repoweight/diet.py` | turning noise into ignore rules for each tool |
| `src/repoweight/pack.py` | ranking and packing files under a budget |
| `src/repoweight/term.py`, `html.py` | terminal and HTML reports |
| `src/repoweight/cli.py` | argument parsing and commands |

## Good first contributions

- **A new noise pattern.** Another lockfile, code generator or asset type. Add it in `classify.py` and a
  parametrized case in `tests/test_classify.py`.
- **A new ignore format.** Another AI tool with its own ignore file. Add it to `FORMATS` and `IGNORE_FILES` in
  `diet.py`, with a test in `tests/test_cli.py`.
- **Estimator accuracy.** Run `python scripts/calibrate.py PATH` (needs tiktoken) on a language we underserve
  and send the numbers with your change.

Look for issues labeled [good first issue](https://github.com/metraflaxtech-png/repoweight/labels/good%20first%20issue).
Comment on an issue before you start so two people don't work on the same thing.

## Pull requests

- Keep PRs focused. One feature or fix per PR.
- Add or update tests. CI runs on Linux, macOS and Windows with Python 3.10 to 3.13.
- Don't add runtime dependencies. Optional extras are fine when they're behind a flag.
- Update `CHANGELOG.md` under "Unreleased".

## Regenerating the README demo

The demo assets come from real runs:

```bash
repoweight gh:vitejs/vite --color always --top 6 > /tmp/vite.ansi
python scripts/render_terminal.py docs/assets/demo.gif --command "repoweight gh:vitejs/vite" < /tmp/vite.ansi
repoweight gh:vitejs/vite --html docs/index.html   # then screenshot it with any headless browser
```

By contributing, you agree that your contributions are licensed under the MIT License.
