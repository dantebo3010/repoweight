"""Turn noise findings into ignore rules for AI coding tools."""

from __future__ import annotations

import json
import posixpath
from dataclasses import dataclass

from .classify import NOISE, NOISE_REASONS
from .scan import FileStat, RepoStat

FORMATS = {
    "gitignore": "gitignore syntax (works for .cursorignore, .aiderignore, .geminiignore, .codeiumignore, .copilotignore)",
    "cursor": ".cursorignore",
    "aider": ".aiderignore",
    "gemini": ".geminiignore",
    "codeium": ".codeiumignore",
    "continue": ".continueignore",
    "claude": ".claude/settings.json permissions.deny entries",
    "json": "machine-readable list of rules",
}

IGNORE_FILES = {
    "cursor": ".cursorignore",
    "aider": ".aiderignore",
    "gemini": ".geminiignore",
    "codeium": ".codeiumignore",
    "continue": ".continueignore",
}


@dataclass
class Rule:
    pattern: str  # gitignore-style pattern, POSIX
    reason: str
    tokens: int
    files: int


def _dir_prefix(path: str, marker_dirs: set[str]) -> str | None:
    parts = path.split("/")
    for i, p in enumerate(parts[:-1]):
        if p.lower() in marker_dirs:
            return "/".join(parts[: i + 1]) + "/"
    return None


def build_rules(repo: RepoStat, min_tokens: int = 500) -> list[Rule]:
    """Group noise files into as few patterns as possible, heaviest first.

    Files inside a vendored/snapshot/fixture directory collapse to the directory.
    Several files sharing a minified or generated suffix collapse to a glob.
    Everything else becomes an exact path. Rules lighter than min_tokens are dropped.
    """
    from .classify import FIXTURE_DIRS, SNAPSHOT_DIRS, VENDOR_DIRS

    groups: dict[tuple[str, str], list[FileStat]] = {}
    for f in repo.files:
        if f.category != NOISE or not f.noise:
            continue
        pattern = None
        if f.noise == "vendored":
            pattern = _dir_prefix(f.path, VENDOR_DIRS)
        elif f.noise == "snapshot":
            pattern = _dir_prefix(f.path, SNAPSHOT_DIRS) or ("*.snap" if f.path.endswith(".snap") else None)
        elif f.noise == "fixture":
            pattern = _dir_prefix(f.path, FIXTURE_DIRS)
        elif f.noise in ("minified", "generated"):
            base = posixpath.basename(f.path)
            for suf in (
                ".min.js",
                ".min.css",
                ".min.mjs",
                ".js.map",
                ".css.map",
                "_pb2.py",
                "_pb2_grpc.py",
                ".pb.go",
                ".g.dart",
                ".freezed.dart",
                ".generated.ts",
            ):
                if base.endswith(suf):
                    pattern = "*" + suf
                    break
        groups.setdefault((pattern or "/" + f.path, f.noise), []).append(f)

    groups = _collapse(groups)

    # A glob that matched a single file reads better as an exact path.
    rules: list[Rule] = []
    for (pattern, reason), fs in groups.items():
        if pattern.startswith("*") and len(fs) == 1:
            pattern = "/" + fs[0].path
        rules.append(Rule(pattern, reason, sum(f.tokens for f in fs), len(fs)))
    rules = [r for r in rules if r.tokens >= min_tokens]
    order = {r: i for i, r in enumerate(NOISE_REASONS)}
    rules.sort(key=lambda r: (-r.tokens, order.get(r.reason, 99), r.pattern))
    return rules


COLLAPSE_AT = 3  # this many exact-path files of one kind collapse into a glob


def _collapse(groups: dict[tuple[str, str], list[FileStat]]) -> dict[tuple[str, str], list[FileStat]]:
    """Collapse many exact paths into globs.

    Assets collapse by extension anywhere in the repo (for example *.svg). Other
    exact paths collapse to dir/*.ext when COLLAPSE_AT or more share a directory.
    """
    out: dict[tuple[str, str], list[FileStat]] = {}
    exact: dict[tuple[str, str], list[FileStat]] = {}
    for (pattern, reason), fs in groups.items():
        if pattern.startswith("/") and len(fs) == 1:
            f = fs[0]
            ext = posixpath.splitext(f.path)[1].lower()
            if reason == "asset" and ext:
                key = ("*" + ext, reason)
            else:
                parent = posixpath.dirname(f.path)
                key = (("/" + parent + "/" if parent else "/") + ("*" + ext if ext else "*"), reason)
            exact.setdefault(key, []).append(f)
        else:
            out.setdefault((pattern, reason), []).extend(fs)
    # Several directories with the same marker name (__snapshots__/, fixtures/) -> one bare name.
    by_base: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for pattern, reason in list(out):
        if not pattern.startswith("*") and pattern.endswith("/"):
            base = pattern.rstrip("/").rsplit("/", 1)[-1]
            by_base.setdefault((base, reason), []).append((pattern, reason))
    for (base, reason), keys in by_base.items():
        if len(keys) >= 2:
            merged: list[FileStat] = []
            for k in keys:
                merged.extend(out.pop(k))
            out.setdefault((base + "/", reason), []).extend(merged)
            continue
        for k in keys:  # anchor single directories to the repo root
            if not k[0].startswith("/"):
                out.setdefault(("/" + k[0], k[1]), []).extend(out.pop(k))
    for key, fs in exact.items():
        if len(fs) >= COLLAPSE_AT:
            out.setdefault(key, []).extend(fs)
        else:
            for f in fs:
                out.setdefault(("/" + f.path, key[1]), []).append(f)
    return out


def saved(rules: list[Rule]) -> int:
    return sum(r.tokens for r in rules)


def render(rules: list[Rule], fmt: str = "gitignore", repo: RepoStat | None = None) -> str:
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}; choose from {', '.join(FORMATS)}")
    if fmt == "json":
        return json.dumps([r.__dict__ for r in rules], indent=2) + "\n"
    if fmt == "claude":
        deny = []
        for r in rules:
            p = r.pattern.lstrip("/")
            if p.endswith("/"):
                p = p + "**"
            elif p.startswith("*"):
                p = "**/" + p
            deny.append(f"Read(./{p})")
        return json.dumps({"permissions": {"deny": deny}}, indent=2) + "\n"
    from .windows import human

    total = saved(rules)
    head = ["# Generated by repoweight: https://github.com/metraflaxtech-png/repoweight"]
    if repo is not None:
        head.append(
            f"# Hides {human(total)} tokens of noise from AI coding agents "
            f"({human(repo.tokens)} -> {human(repo.tokens - total)} tokens)."
        )
    lines = head
    by_reason: dict[str, list[Rule]] = {}
    for r in rules:
        by_reason.setdefault(r.reason, []).append(r)
    rank = {name: i for i, name in enumerate(NOISE_REASONS)}
    for reason in sorted(by_reason, key=lambda k: rank.get(k, 99)):
        group = sorted(by_reason[reason], key=lambda r: (-r.tokens, r.pattern))
        lines.append("")
        lines.append(f"# {reason}: {human(sum(r.tokens for r in group))} tokens")
        lines.extend(r.pattern for r in group)
    return "\n".join(lines) + "\n"


def merge_claude_settings(existing: str, rules: list[Rule]) -> str:
    """Merge deny rules into an existing .claude/settings.json text, keeping other keys."""
    data = json.loads(existing) if existing.strip() else {}
    new = json.loads(render(rules, "claude"))["permissions"]["deny"]
    perms = data.setdefault("permissions", {})
    deny = perms.setdefault("deny", [])
    for d in new:
        if d not in deny:
            deny.append(d)
    return json.dumps(data, indent=2) + "\n"


def merge_ignore_file(existing: str, rules: list[Rule], repo: RepoStat | None = None) -> str:
    """Append rules missing from an existing ignore file (idempotent)."""
    have = {ln.strip() for ln in existing.splitlines()}
    missing = [r for r in rules if r.pattern not in have]
    if not missing:
        return existing
    block = render(missing, "gitignore", repo)
    sep = "" if not existing or existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
    return existing + sep + block
