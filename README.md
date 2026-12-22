<div align="center">
<h1><img src="docs/mark.svg" width="44" alt=""> repoweight</h1>

[![CI](https://github.com/metraflaxtech-png/repoweight/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/metraflaxtech-png/repoweight/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/repoweight)](https://pypi.org/project/repoweight/)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Python](https://img.shields.io/pypi/pyversions/repoweight)](https://pypi.org/project/repoweight/)

**See what changed your context.**

<a href="https://metraflaxtech-png.github.io/repoweight/examples/context-diff.html"><img src="docs/hero.svg" width="100%" alt="Flask Context Diff: 60,899 added estimated tokens; 60,375 came from uv.lock"></a>

</div>

repoweight measures how much context a repo costs a coding agent. See which files
drive growth, compare two Git commits, or gate context growth by path in CI.
No API keys or runtime dependencies.

## 30-second quickstart

```bash
# run it once without installing (needs uv)
uvx repoweight .

# or install it
pipx install repoweight   # or: pip install repoweight
repoweight .                        # weigh the current repo
repoweight gh:pallets/flask --open  # any GitHub repo, opens the interactive treemap
```

[Good first issues](https://github.com/metraflaxtech-png/repoweight/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22+no%3Aassignee) · [Live Context Diff](https://metraflaxtech-png.github.io/repoweight/examples/context-diff.html)

## Why

Coding agents read your repo through a keyhole. Every lockfile, minified bundle, snapshot,
generated stub and 100K-token changelog they pull in pushes real code out of the context
window, and you pay for those tokens on every turn.

Most people guess. repoweight measures:

- **How heavy is this repo?** Tokens per file, directory, language and category.
- **Does it fit?** A fit chart for every common window, from 8K local models to 2M-token frontier models.
- **What's dead weight?** Lockfiles, minified and generated code, vendored code, snapshots, fixtures, big data files, SVG assets, changelogs and bundled license text.
- **How do I fix it?** Ready-to-use ignore rules for each tool, written for you with one flag.
- **What should the agent read first?** A budget-aware `pack` that picks the most central files for a token budget.

## Context Diff

Find which files or ignore rules changed the context an agent could read between two commits.
Get a signed change map, before/after counts and file evidence in one standalone report.

![Context Diff on Flask: most of the token growth came from uv.lock](docs/assets/context-diff.svg)

```sh
repoweight diff --demo --html context-diff.html
```

Context Diff requires repoweight 0.2.0 or newer. To try it from a checkout, run `pip install .` first.

The bundled demo is the actual Flask 3.1.2 → 3.1.3 comparison. Open `context-diff.html`,
select `uv.lock`, then inspect its contribution in the evidence panel.
[Try the live Context Diff report](https://metraflaxtech-png.github.io/repoweight/examples/context-diff.html) · [Design](docs/context-diff-design.md)

```text
CONTEXT DIFF  2c1b30d0 → 22d92470  ·  gitignore
403,056 → 463,955 tokens (+60,899)  ·  estimated, about ±5%
Content / paths +60,899  ·  Scope +0
   +60,375  edit      "uv.lock"
    +1,001  add       "docs/gevent.rst"
      -577  edit      "docs/deploying/eventlet.rst"
```

For a PR, fetch both Git refs and run:

```sh
repoweight diff origin/main HEAD --merge-base --profile cursor --fail-above-delta 20k --html context-diff.html
```

`--json` exports a versioned report. Exit code **1** means growth exceeded the requested budget;
**2** means the comparison could not be made. For a file-list comparison, pass
`--base-manifest` and/or `--head-manifest` with JSON arrays of repo-relative paths.
`--profile tracked` ignores no files; `gitignore` uses committed nested rules,
and the agent-specific profiles add their root ignore file (see `repoweight diff --help`). These are
explicit Git-style models, not reproductions of agent internals. Counts exclude binaries,
symlinks, submodules and files over 4 MB. They are sums of file token counts, not actual
model requests. Use `--exact` with `pip install '.[exact]'` for exact per-file tokenizer counts.

### Set a budget for each path

Path budgets require repoweight 0.3.0 or newer. A repo-wide limit can hide growth in
one package. Check paths independently with
a versioned JSON policy:

```json
{
  "version": 1,
  "rules": [
    {"path": "src", "max_growth": 500, "max_tokens": 60000},
    {"path": "docs", "max_growth": 2000}
  ]
}
```

```sh
git show origin/main:context-budget.json > /tmp/base-context-budget.json
repoweight diff origin/main HEAD --merge-base --budget-file /tmp/base-context-budget.json --html budget.html
```

Use the policy from a trusted ref in CI so a PR cannot loosen its own limits.
A path matches a repo-relative file or directory and its descendants. Use `.` for
the whole tree. Overlapping rules are evaluated separately. An unmatched path or
invalid policy exits **2**, and any exceeded cap exits **1** after writing the report.
Absolute limits include unchanged in-scope files; growth is head minus base within
each path. All counts use the comparison’s chosen profile and tokenizer.

On Flask 3.1.2 → 3.1.3, the source and docs limits pass, but `uv.lock`
adds 60,375 estimated tokens against a 20,000-token cap.

[See the Flask budget report](https://metraflaxtech-png.github.io/repoweight/examples/context-budget.html)
· [Example policy](docs/examples/context-budget.json)

<details>
<summary>Reproduce the sample measurements</summary>

Run `repoweight diff --repo PATH BASE HEAD --profile gitignore --json` against a
clone of each repo. Both refs must be present. The default estimator gives:

| Repo and tags | Base commit | Head commit | Base tokens | Head tokens | Delta |
| --- | --- | --- | ---: | ---: | ---: |
| [Flask](https://github.com/pallets/flask) 3.1.2 → 3.1.3 | `2c1b30d0503cfb064f1cb252e6614a06915a362a` | `22d924701a6ae2e4cd01e9a15bbaf3946094af65` | 403,056 | 463,955 | +60,899 |
| [Click](https://github.com/pallets/click) 8.3.0 → 8.3.3 | `00fadb8904387158ce6e9aa1573be770446895c1` | `c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0` | 315,733 | 382,833 | +67,100 |
| [HTTPX](https://github.com/encode/httpx) 0.27.2 → 0.28.1 | `609df7ecc0f7cb10a1c998aa9c269bba77337c5f` | `26d48e0634e6ee9cdc0533996db289ce4b430177` | 275,880 | 272,887 | −2,993 |

</details>

## The treemap

`repoweight . --open` writes a single self-contained HTML file (no CDN, works offline) and opens it.
Area is tokens. Click a directory to zoom in, right-click to zoom out, hover for details. Switch between
category and language colors, and press **Hide noise** to see the repo your agent *should* read.

<img src="docs/assets/treemap.png" alt="Interactive token treemap of the vite repository, colored by category, with the context-fit panel and diet rules in the sidebar" width="100%">

Try it live: [vite](https://metraflaxtech-png.github.io/repoweight/) (2M tokens) ·
[flask](https://metraflaxtech-png.github.io/repoweight/examples/flask.html) (416K tokens) ·
[Context Diff](https://metraflaxtech-png.github.io/repoweight/examples/context-diff.html) (Flask 3.1.2 → 3.1.3).

## Put your repo on a diet

```console
$ repoweight diet --write cursor,claude
wrote .cursorignore
wrote .claude/settings.json
repoweight: 10 rules hide 778K tokens (2.04M -> 1.26M)
```

`diet` groups noise into as few rules as it can (`*.svg`, `__snapshots__/`, `/pnpm-lock.yaml`) and
**merges** them into existing files without touching your other settings. Running it twice changes nothing.

| What to write | Target | Format |
| --- | --- | --- |
| Agent ignore files | `.cursorignore`, `.aiderignore`, `.geminiignore`, `.codeiumignore`, `.continueignore` | gitignore syntax |
| Agent settings | `.claude/settings.json` | `permissions.deny` entries such as `Read(./pnpm-lock.yaml)` |
| Custom output | stdout | Choose a format with `repoweight diet --help`. |

## Create a badge

`repoweight badge . -o repoweight.svg` writes a self-contained SVG showing tokens after the diet.
Use `--total` to show the raw token count instead.

### Check a budget on pull requests

Add a versioned `context-budget.json` to your base branch (see the
[example policy](docs/examples/context-budget.json)), then copy
[`pr-context-budget.yml`](docs/examples/pr-context-budget.yml) into `.github/workflows/`.

The check reads the policy from the PR event’s **base commit**, not the proposed
changes. It compares the PR head against the merge base, using the released
repoweight wheel and a read-only token. It does not run scripts from the checkout.
GitHub’s normal approval rules for fork workflows still apply.

| Result | What you get |
| --- | --- |
| Within budget | Passing check and a downloadable HTML + JSON report |
| Over budget | Failing check with the same reports, so you can see which path grew |
| Missing or invalid policy | Failing check with a setup error rather than an empty report |

[![Example PR report showing api.py increased from 2 to 7 estimated tokens](docs/assets/pr-context-budget.svg)](https://metraflaxtech-png.github.io/repoweight/examples/pr-context-budget.html)

Open the `context-budget` artifact from the Actions run. The
[interactive example](https://metraflaxtech-png.github.io/repoweight/examples/pr-context-budget.html)
is an actual report from a small test repository: the PR loosens the budget,
but the base policy still flags the growth in `api.py`. For a larger example, see
the [Flask report](https://metraflaxtech-png.github.io/repoweight/examples/context-budget.html).
Token counts are estimates and follow the repository’s ignore rules.
Review changes to those rules like any other change.

## Pack the right files for a budget

```bash
repoweight pack . --budget 100k -o context.md      # Markdown, one fenced block per file
repoweight pack . --budget 32k --format xml        # XML for models that like tagged context
```

`pack` skips noise, then ranks files by how useful they are to an agent: root docs (README and agent instructions), entry points, **how often other files reference them**, and recent git churn. It fills the budget
greedily and checks the rendered output against the budget, so a 32K local model gets the 32K that matter most.

## Use it in CI

Fail the build when the repo gets too heavy for your agents, and get a report in the job summary:

```yaml
- uses: actions/checkout@v7
- uses: metraflaxtech-png/repoweight@v0.3.0
  with:
    fail-above: 400k   # tokens after the diet
```

Or call the CLI directly: `repoweight . --fail-above 400k` exits with code 1 when the lean repo is over the limit.
`--json` prints everything (files, categories, noise, diet rules, window fit) for your own tooling.

## How it works

1. **Discover files.** In a git repo it uses `git ls-files --cached --others --exclude-standard`, so it follows your
   `.gitignore`. Outside git it walks the tree and skips `node_modules`, virtualenvs, build output and caches.
2. **Count tokens.** A built-in estimator mimics BPE tokenizers: it splits text into the same kinds of pieces
   (words with a leading space, digit groups, punctuation runs, whitespace runs) and charges each piece by length.
   It was calibrated against tiktoken's `o200k_base` on Python, TypeScript, Rust, Markdown, JSON and YAML and lands within about 5% per repository
   ([calibration script](scripts/calibrate.py)). Want exact numbers? `pip install tiktoken` and pass `--exact`.
   Files over 4 MB are sampled and extrapolated, so huge repos stay fast. Files are read in parallel.
3. **Classify.** Each file is source, test, docs, config, data, binary or **noise**. Noise detection uses file
   names (20+ lockfile names, `.min.js`, `_pb2.py`, `.pb.go`), directories (`vendor/`, `__snapshots__/`,
   `fixtures/`), content (generated-code markers in header comments, average line length for minified files) and size
   (large CSV/JSON/fixtures, changelogs over 5K tokens, bundled license text).
4. **Report.** A terminal report, a JSON dump, or a self-contained HTML treemap (a squarified layout in plain
   JavaScript with no libraries, with the data embedded and safely escaped).

## How it compares

| | Measures | Unit | Shows what to cut | Writes agent ignore rules | Visual |
| --- | --- | --- | --- | --- | --- |
| `cloc` / `tokei` | code size | lines | no | no | table |
| repomix / code2prompt | packs a repo into one prompt | tokens | partly | no | text |
| token tree CLIs | per-file token counts | tokens | no | no | text tree |
| In-agent context report | one live session | tokens | no | no | text |
| **repoweight** | **the whole repo vs. every context window** | **tokens** | **yes, by noise type** | **yes, in agent config formats** | **interactive treemap** |

repoweight works alongside these tools: run `repoweight diet` first and the packers and agents all read less noise.

## Command reference

```text
repoweight [scan] [TARGET] [--open] [--html FILE] [--json] [--top N] [--window 64k]
                           [--fail-above TOKENS] [--exact] [--exclude GLOB] [--no-git]
repoweight diet [TARGET] [--format gitignore|cursor|aider|gemini|codeium|continue|claude|json] [--write cursor,aider,gemini,codeium,continue,claude]
repoweight badge [TARGET] [-o FILE] [--total]
repoweight pack [TARGET] [--budget 100k] [--format markdown|xml] [--tests] [-o FILE]
```

`TARGET` is a local path (default `.`), a GitHub URL, or `gh:owner/repo`. Remote repos are shallow-cloned into a
temporary directory and deleted afterwards.

## Roadmap

- [ ] More exact tokenizers as optional extras
- [ ] Post the Context Diff summary from the GitHub Action
- [ ] MCP server mode so agents can ask "what should I read for this task under 50K tokens?"
- [ ] Per-package budgets for monorepos
- [ ] A shareable SVG badge: ![tokens](https://img.shields.io/badge/repo%20weight-416K%20tokens-blue)
- [ ] `npx repoweight` wrapper and a PyPI release

Have an idea? [Open an issue](https://github.com/metraflaxtech-png/repoweight/issues). Issues labeled
[good first issue](https://github.com/metraflaxtech-png/repoweight/labels/good%20first%20issue) are scoped for a first PR.

## Contributing

PRs are welcome. The code is small, typed, and has no runtime dependencies:

```bash
git clone https://github.com/metraflaxtech-png/repoweight && cd repoweight
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest && ruff check .
```

See [CONTRIBUTING.md](CONTRIBUTING.md). New noise patterns (another lockfile, another code generator) are the easiest first PR:
add the rule in `src/repoweight/classify.py` and a test case in `tests/test_classify.py`.

## Related projects

Other open-source tools for AI coding agents by the same author:
[mcp-server-repo-context](https://github.com/metraflaxtech-png/mcp-server-repo-context) (token-budgeted repo context over MCP),
[llm-tool-schema-lint](https://github.com/metraflaxtech-png/llm-tool-schema-lint),
[prompttest](https://github.com/metraflaxtech-png/prompttest).

## License

[MIT](LICENSE) © 2026 Sangram More
