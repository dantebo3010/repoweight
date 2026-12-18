<div align="center">

# repoweight

**See how much your repo weighs in LLM tokens, what's wasting context, and how to fit it into any context window.**

One command. An interactive treemap. Explain how a PR changes agent context with Context Diff. Generate ignore rules for Claude Code, Cursor, Aider and Gemini CLI.
Zero dependencies, no API keys, nothing leaves your machine.

[![CI](https://github.com/metraflaxtech-png/repoweight/actions/workflows/ci.yml/badge.svg)](https://github.com/metraflaxtech-png/repoweight/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[**Live demo: the vite repo as a token treemap**](https://metraflaxtech-png.github.io/repoweight/) ·
[Quickstart](#30-second-quickstart) · [Context Diff](#context-diff) · [How it works](#how-it-works) · [GitHub Action](#use-it-in-ci)

<img src="docs/assets/demo.gif" alt="repoweight scanning the vite repository in a terminal: 2.04M tokens, context-fit bars for 8K to 2M windows, heaviest files, and a diet that cuts 38%" width="760">

</div>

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

## 30-second quickstart

```bash
# run it once without installing (needs uv)
uvx repoweight .

# or install it
pipx install repoweight   # or: pip install repoweight
repoweight .                        # weigh the current repo
repoweight gh:pallets/flask --open  # any GitHub repo, opens the interactive treemap
```

## Context Diff

Find which files or ignore rules changed the context an agent could read between two commits.
Get a signed change map, before/after counts and file evidence in one standalone report.

![Context Diff on Flask: most of the token growth came from uv.lock](docs/assets/context-diff.svg)

```sh
# From a checkout of this branch; the published 0.1.1 package does not include diff.
pip install .
repoweight diff --demo --html context-diff.html
```

The bundled demo is the actual Flask 3.1.2 → 3.1.3 comparison. Open `context-diff.html`,
select `uv.lock`, then inspect its contribution in the evidence panel.
[Report source](docs/examples/context-diff.html) · [Design](docs/context-diff-design.md)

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
and `cursor`, `aider` and `gemini` add the corresponding root rule file. These are
explicit Git-style models, not reproductions of agent internals. Counts exclude binaries,
symlinks, submodules and files over 4 MB. They are sums of file token counts, not actual
model requests. Use `--exact` with `pip install '.[exact]'` for exact per-file tokenizer counts.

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
[flask](https://metraflaxtech-png.github.io/repoweight/examples/flask.html) (416K tokens).

## Put your repo on a diet

```console
$ repoweight diet --write cursor,claude
wrote .cursorignore
wrote .claude/settings.json
repoweight: 10 rules hide 778K tokens (2.04M -> 1.26M)
```

`diet` groups noise into as few rules as it can (`*.svg`, `__snapshots__/`, `/pnpm-lock.yaml`) and
**merges** them into existing files without touching your other settings. Running it twice changes nothing.

| Tool | Target | Format |
| --- | --- | --- |
| Cursor | `.cursorignore` | gitignore syntax |
| Aider | `.aiderignore` | gitignore syntax |
| Gemini CLI | `.geminiignore` | gitignore syntax |
| Windsurf / Codeium | `.codeiumignore` | gitignore syntax |
| Continue | `.continueignore` | gitignore syntax |
| Claude Code | `.claude/settings.json` | `permissions.deny` entries such as `Read(./pnpm-lock.yaml)` |
| Anything else | stdout | `repoweight diet --format gitignore|claude|json` |

## Create a badge

`repoweight badge . -o repoweight.svg` writes a self-contained SVG showing tokens after the diet.
Use `--total` to show the raw token count instead.

## Pack the right files for a budget

```bash
repoweight pack . --budget 100k -o context.md      # Markdown, one fenced block per file
repoweight pack . --budget 32k --format xml        # XML for models that like tagged context
```

`pack` skips noise, then ranks files by how useful they are to an agent: root docs (README, AGENTS.md,
CLAUDE.md), entry points, **how often other files reference them**, and recent git churn. It fills the budget
greedily and checks the rendered output against the budget, so a 32K local model gets the 32K that matter most.

## Use it in CI

Fail the build when the repo gets too heavy for your agents, and get a report in the job summary:

```yaml
- uses: actions/checkout@v7
- uses: metraflaxtech-png/repoweight@v0.1.1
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
| Claude Code `/context` | one live session | tokens | no | no | text |
| **repoweight** | **the whole repo vs. every context window** | **tokens** | **yes, by noise type** | **Cursor, Aider, Gemini CLI, Claude Code** | **interactive treemap** |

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

- [ ] Exact counts for more tokenizers (Anthropic, Gemini, Llama) behind optional extras
- [ ] `repoweight diff`: how many tokens a branch or PR adds, as a PR comment from the Action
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
[prompttest](https://github.com/metraflaxtech-png/prompttest),
[claude-code-hooks-starter](https://github.com/metraflaxtech-png/claude-code-hooks-starter).

## License

[MIT](LICENSE) © 2026 Sangram More
