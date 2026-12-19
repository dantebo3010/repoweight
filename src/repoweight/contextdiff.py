"""Compare committed context snapshots without checking out or running their contents."""

from __future__ import annotations

import os
import subprocess
import tempfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

from .classify import classify
from .contextbudget import Rule as BudgetRule
from .contextbudget import evaluate
from .scan import BINARY_SNIFF, MAX_READ_BYTES
from .tokens import TokenCounter

PROFILE_RULES = {
    "tracked": None,
    "gitignore": ".gitignore",
    "cursor": ".cursorignore",
    "aider": ".aiderignore",
    "gemini": ".geminiignore",
}
RULE_LIMIT = 1_000_000


@dataclass(frozen=True)
class Entry:
    mode: str
    oid: str
    size: int


@dataclass(frozen=True)
class Rule:
    file: str
    line: int
    pattern: str


@dataclass(frozen=True)
class Weight:
    tokens: int
    lines: int = 0
    chars: int = 0
    prefix: str = ""
    skip: str | None = None


@dataclass(frozen=True)
class File:
    path: str
    oid: str
    bytes: int
    category: str
    language: str
    noise_reason: str | None
    tokens: int
    scope: str
    skip: str | None
    rule: Rule | None

    @property
    def visible(self) -> int:
        return self.tokens if self.scope == "included" else 0


def _env() -> dict[str, str]:
    # Prevent caller environment from selecting another repository or overriding config.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_NO_REPLACE_OBJECTS="1")
    return env


def _git(root: Path, *args: str, data: bytes | None = None, ok: tuple[int, ...] = (0,)) -> bytes:
    p = subprocess.run(
        ["git", "-C", str(root), *args],
        input=data,
        capture_output=True,
        env=_env(),
        check=False,
    )
    if p.returncode not in ok:
        err = p.stderr.decode("utf-8", "replace").strip()
        raise ValueError(err or f"git {args[0]} exited {p.returncode}")
    return p.stdout


def _commit(root: Path, ref: str) -> str:
    try:
        return _git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip().decode()
    except ValueError as exc:
        raise ValueError(
            f"cannot resolve Git commit {ref!r}; fetch the ref if this is a shallow clone"
        ) from exc


def _tree(root: Path, oid: str) -> dict[str, Entry]:
    data = _git(root, "ls-tree", "-rz", "-l", "--full-tree", oid)
    entries = {}
    for record in data.rstrip(b"\0").split(b"\0") if data else ():
        meta, path = record.split(b"\t", 1)
        mode, _kind, blob, size = meta.split()
        entries[os.fsdecode(path)] = Entry(mode.decode(), blob.decode(), int(size) if size != b"-" else 0)
    return entries


def _blobs(root: Path, entries: dict[str, int]) -> Iterator[tuple[str, bytes]]:
    """Read one bounded blob at a time, with one Git process for distinct object IDs."""
    if not entries:
        return
    with subprocess.Popen(
        ["git", "-C", str(root), "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env=_env(),
    ) as p:
        assert p.stdin is not None and p.stdout is not None
        try:
            for oid, size in entries.items():
                p.stdin.write(oid.encode("ascii") + b"\n")
                p.stdin.flush()
                fields = p.stdout.readline().split()
                expected = [oid.encode("ascii"), b"blob", str(size).encode("ascii")]
                if fields != expected:
                    raise ValueError(f"Git did not return the expected blob {oid}")
                data = p.stdout.read(size)
                if len(data) != size or p.stdout.read(1) != b"\n":
                    raise ValueError(f"incomplete Git blob {oid}")
                yield oid, data
        finally:
            # A caller error can leave a pipe open. Stop the child before __exit__ waits.
            p.stdin.close()
            if p.poll() is None:
                p.terminate()


def _is_regular(entry: Entry) -> bool:
    return entry.mode in ("100644", "100755")


def _safe_rule_path(path: str) -> bool:
    parts = path.split("/")
    return all(part not in ("", ".", "..") and part.lower() != ".git" for part in parts) and not (
        "\\" in path or ":" in path
    )


def _rules_for(entries: dict[str, Entry], overlay: str | None) -> dict[str, Entry]:
    rules = {
        p: e
        for p, e in entries.items()
        if _is_regular(e) and (PurePosixPath(p).name == ".gitignore" or p == overlay)
    }
    for path, entry in rules.items():
        if entry.size > RULE_LIMIT or not _safe_rule_path(path):
            raise ValueError(f"unsupported ignore file path or size: {path!r}")
    return rules


def _ignore(
    root: Path,
    entries: dict[str, Entry],
    profile: str,
    files: dict[str, Entry],
) -> dict[str, Rule]:
    if not files or not entries:
        return {}
    data = dict(_blobs(root, {e.oid: e.size for e in files.values()}))
    overlay = PROFILE_RULES[profile]
    with tempfile.TemporaryDirectory(prefix="repoweight-rules-") as tmp:
        shadow = Path(tmp)
        _git(shadow, "init", "--quiet", "--template=")
        root_rules = data[files[".gitignore"].oid] if ".gitignore" in files else b""
        if root_rules and not root_rules.endswith(b"\n"):
            root_rules += b"\n"
        root_lines = root_rules.count(b"\n")
        if overlay in files and overlay != ".gitignore":
            root_rules += data[files[overlay].oid]
        (shadow / ".gitignore").write_bytes(root_rules)
        for path, entry in files.items():
            if path in (".gitignore", overlay):
                continue
            rule_file = shadow / path
            rule_file.parent.mkdir(parents=True, exist_ok=True)
            rule_file.write_bytes(data[entry.oid])
        matches = _git(
            shadow,
            "-c",
            f"core.excludesFile={os.devnull}",
            "check-ignore",
            "--no-index",
            "-z",
            "-v",
            "--stdin",
            data=b"".join(os.fsencode(p) + b"\0" for p in entries),
            ok=(0, 1),
        )
    result = {}
    records = matches.split(b"\0")
    for idx in range(0, len(records) - 1, 4):
        source, line, pattern, path = records[idx : idx + 4]
        if not pattern or pattern.startswith(b"!"):
            continue
        filename = os.fsdecode(source).removeprefix("./")
        number = int(line)
        if filename == ".gitignore" and overlay != ".gitignore" and number > root_lines:
            assert overlay is not None
            filename, number = overlay, number - root_lines
        result[os.fsdecode(path)] = Rule(filename, number, os.fsdecode(pattern))
    return result


def load_manifest(path: Path | None) -> set[str] | None:
    if path is None:
        return None
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not all(
        isinstance(p, str) and _safe_rule_path(p) and "\0" not in p for p in data
    ):
        raise ValueError("a manifest must be a JSON array of repo-relative POSIX file paths")
    return set(data)


def _files(
    entries: dict[str, Entry],
    ignored: dict[str, Rule],
    manifest: set[str] | None,
    weights: dict[str, Weight],
    cap: int,
) -> dict[str, File]:
    result = {}
    for path, entry in entries.items():
        rule = ignored.get(path)
        scope = (
            "ignored"
            if rule
            else "outside manifest"
            if manifest is not None and path not in manifest
            else "included"
        )
        if not _is_regular(entry):
            weight = Weight(0, skip="symlink" if entry.mode == "120000" else "submodule")
        elif entry.size > cap:
            weight = Weight(0, skip="large blob")
        else:
            weight = weights[entry.oid]
        cat = classify(
            path,
            binary=weight.skip == "binary",
            head=weight.prefix,
            tokens=weight.tokens,
            lines=weight.lines,
            chars=weight.chars,
        )
        result[path] = File(
            path=path,
            oid=entry.oid,
            bytes=entry.size,
            category=cat.category,
            language=cat.language,
            noise_reason=cat.noise,
            tokens=weight.tokens,
            scope=scope,
            skip=weight.skip,
            rule=rule,
        )
    return result


def _renames(root: Path, base: str, head: str) -> dict[str, str]:
    data = _git(
        root,
        "diff-tree",
        "--no-commit-id",
        "--no-ext-diff",
        "--no-textconv",
        "--name-status",
        "-r",
        "-z",
        "-M",
        "-l1000",
        "--diff-filter=R",
        base,
        head,
        "--",
    )
    parts = data.rstrip(b"\0").split(b"\0") if data else []
    return {os.fsdecode(parts[i]): os.fsdecode(parts[i + 1]) for i in range(1, len(parts), 3)}


def _serialized(file: File | None) -> dict | None:
    return dict(asdict(file), counted_tokens=file.visible) if file else None


def _totals(files: dict[str, File]) -> dict:
    return {
        "tokens": sum(f.visible for f in files.values()),
        "tracked_files": len(files),
        "counted_files": sum(f.scope == "included" and f.skip is None for f in files.values()),
        "scopes": dict(sorted(Counter(f.scope for f in files.values()).items())),
        "unmeasured_in_scope": dict(
            sorted(Counter(f.skip for f in files.values() if f.skip and f.scope == "included").items())
        ),
    }


def compare(
    root: Path,
    base: str,
    head: str,
    counter: TokenCounter,
    tokenizer: str,
    *,
    profile: str = "gitignore",
    base_manifest: set[str] | None = None,
    head_manifest: set[str] | None = None,
    cap: int = MAX_READ_BYTES,
    merge_base: bool = False,
    threshold: int | None = None,
    budget_rules: tuple[BudgetRule, ...] = (),
) -> dict:
    if profile not in PROFILE_RULES or not 0 < cap <= MAX_READ_BYTES:
        raise ValueError("unknown profile or blob cap out of range")
    base, head = _commit(root, base), _commit(root, head)
    if merge_base:
        base = _git(root, "merge-base", base, head).strip().decode()
    left, right = _tree(root, base), _tree(root, head)
    objects = {
        e.oid: e.size for tree in (left, right) for e in tree.values() if _is_regular(e) and e.size <= cap
    }
    weights = {}
    for oid, raw in _blobs(root, objects):
        if b"\0" in raw[:BINARY_SNIFF]:
            weights[oid] = Weight(0, skip="binary")
            continue
        txt = raw.decode("utf-8", "replace")
        weights[oid] = Weight(
            counter(txt), txt.count("\n") + bool(txt and not txt.endswith("\n")), len(txt), txt[:4096]
        )
    overlay = PROFILE_RULES[profile]
    li = _ignore(root, left, profile, _rules_for(left, overlay)) if profile != "tracked" else {}
    ri = _ignore(root, right, profile, _rules_for(right, overlay)) if profile != "tracked" else {}
    before = _files(left, li, base_manifest, weights, cap)
    after = _files(right, ri, head_manifest, weights, cap)
    renames = _renames(root, base, head)
    pairs = [(p, p) for p in before.keys() & after.keys()]
    pairs += [(p, q) for p, q in renames.items() if p in before and q in after]
    pairs += [(p, None) for p in before.keys() - after.keys() - renames.keys()]
    pairs += [(None, p) for p in after.keys() - before.keys() - set(renames.values())]
    changes = []
    for p, q in pairs:
        old, new = before.get(p), after.get(q)
        if old == new:
            continue
        delta = (new.visible if new else 0) - (old.visible if old else 0)
        # Apply scope at the old weight, then content at the new scope, so all rows reconcile.
        scope_delta = (
            old.tokens * (int(new.scope == "included") - int(old.scope == "included")) if old and new else 0
        )
        kind = (
            "add"
            if old is None
            else "remove"
            if new is None
            else "rename"
            if p != q
            else (
                "scope"
                if old.oid == new.oid and old.scope != new.scope
                else "edit"
                if old.oid != new.oid
                else "metadata"
            )
        )
        changes.append(
            {
                "kind": kind,
                "path": q or p,
                "before": _serialized(old),
                "after": _serialized(new),
                "delta": delta,
                "scope_delta": scope_delta,
                "content_delta": delta - scope_delta,
            }
        )
    changes.sort(key=lambda x: (-abs(x["delta"]), x["path"], x["kind"]))
    totals_before, totals_after = _totals(before), _totals(after)
    delta = totals_after["tokens"] - totals_before["tokens"]
    if delta != sum(row["delta"] for row in changes):
        raise ValueError("Git comparison did not reconcile; refusing to report incomplete attribution")
    budget = (
        evaluate(
            budget_rules, {p: f.visible for p, f in before.items()}, {p: f.visible for p, f in after.items()}
        )
        if budget_rules
        else []
    )
    return {
        "schema": "repoweight.context-diff.v1",
        "profile": profile,
        "tokenizer": tokenizer,
        "base": dict(totals_before, commit=base),
        "head": dict(totals_after, commit=head),
        "delta": delta,
        "scope_delta": sum(row["scope_delta"] for row in changes),
        "content_delta": sum(row["content_delta"] for row in changes),
        "threshold": threshold,
        "over_budget": (threshold is not None and delta > threshold)
        or any(row["violated"] for row in budget),
        **({"budget_rules": budget} if budget else {}),
        "coverage": {
            "base_manifest_missing": sorted(base_manifest - left.keys()) if base_manifest is not None else [],
            "head_manifest_missing": sorted(head_manifest - right.keys())
            if head_manifest is not None
            else [],
            "max_blob_bytes": cap,
            "distinct_blobs_measured": len(weights),
            "modeled_not_session_tokens": True,
        },
        "changes": changes,
    }
