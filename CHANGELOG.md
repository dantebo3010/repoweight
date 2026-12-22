# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Tests

- Check that invalid UTF-8 in a budget file reports the file name and prevents HTML output.
- Check that a path budget still matches a deleted file and reports its full token count as a decrease.
- Check that a symlinked base budget policy is rejected.
### Added

- Regression coverage for combined token and growth limits at the boundary and one token over.

## [0.3.0] - 2026-12-19

### Added

- Set per-path growth and absolute token caps with `repoweight diff --budget-file`. Each check uses the full base and head snapshots and reports its limits in terminal, JSON and standalone HTML.
- See the policy in action in a pinned Flask comparison, including the lockfile that exceeds its cap.

## [0.2.0] - 2026-12-18

### Added

- Compare two Git refs with `repoweight diff`. See how file edits, moves and ignore rules changed the token count, with before/after evidence in a standalone HTML report.
- Export the diff as JSON or enforce a growth budget in CI with `--fail-above-delta`.
- Run `repoweight diff --demo --html context-diff.html` for a bundled Flask comparison. The report flags lockfiles and other noise.

## [0.1.1] - 2026-12-17

### Added

- Add a self-contained SVG token weight badge command (`repoweight badge`). Thanks @laozhej ([#10](https://github.com/metraflaxtech-png/repoweight/pull/10)).
- Detect additional Swift, Terraform, R, Julia and Paket lockfiles and generated .NET files. Thanks @laozhej ([#8](https://github.com/metraflaxtech-png/repoweight/pull/8)).
- Support Windsurf and Continue ignore files in `diet --write`. Thanks @laozhej ([#9](https://github.com/metraflaxtech-png/repoweight/pull/9)).

### Fixed

- Add keyboard navigation and focus indicators to the HTML treemap. Thanks @laozhej ([#11](https://github.com/metraflaxtech-png/repoweight/pull/11)).

## [0.1.0] - 2026-12-17

### Added

- `repoweight scan`: weighs every file in tokens and prints a terminal report with context-window fit (8K to 2M),
  categories, heaviest directories and files, and a diet summary.
- Dependency-free token estimator calibrated against tiktoken `o200k_base` (about 5% per repo), plus `--exact` with tiktoken.
- Noise detection: lockfiles, minified bundles and source maps, generated code, vendored code, snapshots, fixtures,
  large data files, SVG assets, big changelogs and bundled license text.
- Interactive, self-contained HTML treemap (`--html`, `--open`) with zoom, hover details, category and language
  colors, and a "hide noise" view.
- `repoweight diet`: ignore rules for Cursor, Aider, Gemini CLI (gitignore syntax) and Claude Code
  (`permissions.deny`), with idempotent `--write` that merges into existing files.
- `repoweight pack`: budget-aware context packing ranked by docs, entry points, references and git churn,
  in Markdown or XML.
- Remote targets: GitHub URLs and `gh:owner/repo` are shallow-cloned to a temp dir.
- `--json` output and `--fail-above` for CI, plus a composite GitHub Action.

[Unreleased]: https://github.com/metraflaxtech-png/repoweight/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/metraflaxtech-png/repoweight/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/metraflaxtech-png/repoweight/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/metraflaxtech-png/repoweight/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/metraflaxtech-png/repoweight/releases/tag/v0.1.0
