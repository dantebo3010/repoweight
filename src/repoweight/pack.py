"""Pack the most useful files of a repo into one prompt-ready file under a token budget."""

from __future__ import annotations

import math
import posixpath
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .classify import BINARY, CONFIG, DATA, DOCS, NOISE, SOURCE, TEST
from .scan import FileStat, RepoStat
from .tokens import TokenCounter, estimate_tokens

CATEGORY_WEIGHT = {DOCS: 0.7, SOURCE: 1.6, CONFIG: 0.15, TEST: 0.5, DATA: 0.05}
LOW_VALUE_DIRS = (
    ".github/",
    ".devcontainer/",
    ".vscode/",
    ".idea/",
    ".circleci/",
    ".husky/",
    "examples/",
    "example/",
    "playground/",
    "benchmarks/",
    "bench/",
    "scripts/",
)
KEY_FILES = {
    "readme.md": 6.0,
    "readme.rst": 6.0,
    "readme": 6.0,
    "agents.md": 6.0,
    "claude.md": 6.0,
    "gemini.md": 5.0,
    "architecture.md": 5.0,
    "contributing.md": 2.0,
    "pyproject.toml": 3.0,
    "package.json": 3.0,
    "cargo.toml": 3.0,
    "go.mod": 3.0,
    "setup.py": 2.0,
    "setup.cfg": 1.5,
    "tsconfig.json": 1.5,
    "makefile": 1.5,
    "dockerfile": 1.5,
    ".cursorrules": 4.0,
}
COMMON_WORDS = {
    "typing",
    "json",
    "logging",
    "types",
    "abc",
    "enum",
    "os",
    "sys",
    "time",
    "datetime",
    "collections",
    "functools",
    "itertools",
    "pathlib",
    "dataclasses",
    "asyncio",
    "warnings",
    "string",
    "random",
    "math",
    "copy",
    "io",
    "test",
    "tests",
    "index",
    "react",
    "readme",
}
ENTRY_NAMES = {"main", "__main__", "__init__", "index", "app", "cli", "server", "lib", "mod", "core", "api"}
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")


@dataclass
class Packed:
    files: list[FileStat]
    tokens: int
    budget: int
    skipped: int
    text: str


def git_churn(root: Path, max_commits: int = 300) -> dict[str, int]:
    """How often each file changed in recent history (empty if not a git repo)."""
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "log", f"-n{max_commits}", "--name-only", "--pretty=format:"],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if out.returncode != 0:
        return {}
    churn: dict[str, int] = {}
    for line in out.stdout.splitlines():
        line = line.strip()
        if line:
            churn[line] = churn.get(line, 0) + 1
    return churn


def _read(root: Path, rel: str) -> str:
    try:
        return (root / rel).read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""


def references(root: Path, files: list[FileStat]) -> dict[str, int]:
    """Count how many other files mention each file's module name (a cheap centrality score)."""
    stems: dict[str, list[str]] = {}
    for f in files:
        stem = posixpath.splitext(posixpath.basename(f.path))[0]
        if stem == "__init__":
            stem = posixpath.basename(posixpath.dirname(f.path)) or stem
        if len(stem) >= 3 and stem.lower() not in COMMON_WORDS:
            stems.setdefault(stem, []).append(f.path)
    refs: dict[str, int] = {}
    if not stems:
        return refs
    for f in files:
        if f.category not in (SOURCE, TEST) or f.tokens > 60_000:
            continue
        seen = set(_WORD.findall(_read(root, f.path)))
        for word in seen & stems.keys():
            for target in stems[word]:
                if target != f.path:
                    refs[target] = refs.get(target, 0) + 1
    return refs


def score(f: FileStat, churn: dict[str, int], refs: dict[str, int]) -> float:
    name = posixpath.basename(f.path).lower()
    depth = f.path.count("/")
    s = CATEGORY_WEIGHT.get(f.category, 0.0)
    s += KEY_FILES.get(name, 0.0) * (1.0 if depth == 0 else 0.25)
    if posixpath.splitext(name)[0] in ENTRY_NAMES and f.category == SOURCE:
        s += 1.0
    s += min(refs.get(f.path, 0), 30) * 0.12
    s += min(churn.get(f.path, 0), 40) * 0.05
    s -= depth * 0.08
    if f.path.startswith(LOW_VALUE_DIRS):
        s -= 0.8
    return s


def choose(
    repo: RepoStat,
    budget: int,
    root: Path,
    include_tests: bool = False,
    overhead: int = 25,
    reserve: int = 150,
) -> tuple[list[FileStat], int]:
    """Greedy pick by value until the budget is spent.

    Returns (files in rank order, estimated tokens). overhead is the per-file cost of
    headers and fences; reserve covers the document header.
    """
    candidates = [
        f
        for f in repo.files
        if f.category not in (NOISE, BINARY) and f.tokens > 0 and (include_tests or f.category != TEST)
    ]
    churn = git_churn(root)
    refs = references(root, candidates)
    ranked = sorted(
        candidates,
        key=lambda f: (-(score(f, churn, refs) - 0.3 * math.log10(f.tokens + overhead)), f.path),
    )
    chosen: list[FileStat] = []
    used = reserve
    for f in ranked:
        cost = f.tokens + overhead
        if score(f, churn, refs) <= 0.2:
            continue
        if used + cost <= budget:
            chosen.append(f)
            used += cost
    return chosen, used


def _fence(text: str) -> str:
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def render(repo: RepoStat, chosen: list[FileStat], root: Path, fmt: str = "markdown") -> str:
    from .windows import human

    total = sum(f.tokens for f in chosen)
    if fmt == "xml":
        out = [f'<repository name="{repo.name}" files="{len(chosen)}" tokens="{total}">']
        for f in sorted(chosen, key=lambda f: f.path):
            body = _read(root, f.path).replace("]]>", "]]]]><![CDATA[>")
            out.append(f'<file path="{f.path}" tokens="{f.tokens}"><![CDATA[{body}]]></file>')
        out.append("</repository>")
        return "\n".join(out) + "\n"
    out = [
        f"# {repo.name}: packed context",
        "",
        f"{len(chosen)} of {len(repo.files)} files, about {human(total)} tokens "
        f"(packed by repoweight, ranked by docs, entry points, references and recent changes).",
        "",
        "## Files",
        "",
    ]
    chosen = sorted(chosen, key=lambda f: f.path)
    out += [f"- {f.path} ({human(f.tokens)})" for f in chosen]
    for f in chosen:
        body = _read(root, f.path)
        fence = _fence(body)
        lang = posixpath.splitext(f.path)[1].lstrip(".")
        out += ["", f"## {f.path}", "", f"{fence}{lang}", body.rstrip("\n"), fence]
    return "\n".join(out) + "\n"


def pack(
    repo: RepoStat,
    budget: int,
    include_tests: bool = False,
    fmt: str = "markdown",
    counter: TokenCounter = estimate_tokens,
) -> Packed:
    root = Path(repo.root)
    chosen, _ = choose(repo, budget, root, include_tests=include_tests)
    text = render(repo, chosen, root, fmt)
    # Trim from the lowest-ranked end if the rendered file still overshoots the budget.
    tokens = counter(text)
    while chosen and tokens > budget:
        chosen = chosen[:-1]
        text = render(repo, chosen, root, fmt)
        tokens = counter(text)
    files = sorted(chosen, key=lambda f: f.path)
    return Packed(files, tokens, budget, len(repo.files) - len(files), text)
