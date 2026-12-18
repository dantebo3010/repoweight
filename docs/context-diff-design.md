# Context Diff: design

**Decision:** Add a Git-native comparison to repoweight, not a separate project. Answer what changed in the source corpus an agent could read, why it changed, and whether it exceeded a budget. A static report is not an agent transcript or a prediction of billed tokens.

## Architecture and data flow

Resolve both references to immutable commits. Stream NUL-delimited tree inventories and rename metadata from Git without checking anything out. Resolve ignore rules for each snapshot in an isolated Git directory, retaining the matching filename, line, and pattern. Estimate or tokenize visible regular text blobs through repoweight's shared tokenizer, with a bounded object-content cache per comparison. Compare the two inventories, classify file changes, and separate content/path churn from visibility-only (rule or manifest) changes. Treat renames with changed profile visibility explicitly rather than hiding their cost.

Export the same versioned report as terminal text, JSON, or a self-contained interactive HTML panel. The visual uses signed bars and before/after totals with clickable file evidence and paths; it needs no service, API key or bundle. An optional file-list manifest on either side limits measurement to named paths, not complete tool events or prompt payloads. Existing scan, pack, diet and badge behavior stays unchanged.

## Boundaries and failure modes

- Profiles model committed file rules with Git-style matching and documented ordering; they do not reproduce editor or agent internals. No global or untracked settings. Manifest omissions are explicit.
- Binary blobs, symlinks, submodules and blobs above the measurement limit are not counted; report coverage. Missing revisions, malformed Git responses and unsafe rule paths fail clearly. A shallow checkout may need both refs fetched. Never execute repository code or expand submodules.
- Keep report rows deterministic. Git filenames are data, not shell input or HTML. Reuse exact token counts for identical object IDs when the optional tokenizer is available; otherwise describe the number as an estimate. Counts are sums over individual files, not a combined prompt.

## Definition of done

Tests demonstrate content-only, rule-only and mixed changes, rename handling, additive attribution, limits and CLI/HTML safety. Existing CI runs alongside a clean wheel install and a one-command demo. Capture reports for pinned commit pairs in existing public repositories, put the actual results and commands in the README, and link the report from the existing project site when it can be verified. Publish to a feature branch without altering main; do not cut a release as part of this work.
