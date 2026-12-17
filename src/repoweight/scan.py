"""Walk a repository and weigh every file in tokens."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .classify import BINARY, NOISE, classify
from .tokens import TokenCounter, estimate_tokens

DEFAULT_SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    ".idea",
    ".vscode",
    "dist",
    "build",
    "target",
    ".next",
    ".nuxt",
    ".svelte-kit",
    ".turbo",
    ".cache",
    "coverage",
    ".gradle",
    ".terraform",
    "out",
    ".parcel-cache",
    ".eggs",
}

MAX_READ_BYTES = 4_000_000  # larger files are sampled and extrapolated
SAMPLE_BYTES = 512_000
BINARY_SNIFF = 8_000


@dataclass
class FileStat:
    path: str  # POSIX path relative to the repo root
    bytes: int
    tokens: int
    lines: int
    category: str
    language: str
    noise: str | None = None
    estimated: bool = False  # True when extrapolated from a sample

    def to_dict(self) -> dict:
        d = {
            "path": self.path,
            "bytes": self.bytes,
            "tokens": self.tokens,
            "lines": self.lines,
            "category": self.category,
            "language": self.language,
        }
        if self.noise:
            d["noise"] = self.noise
        if self.estimated:
            d["sampled"] = True
        return d


@dataclass
class RepoStat:
    name: str
    root: str
    files: list[FileStat] = field(default_factory=list)
    counter_label: str = ""
    source: str = "local"  # local path or the remote URL scanned

    @property
    def tokens(self) -> int:
        return sum(f.tokens for f in self.files)

    @property
    def lean_tokens(self) -> int:
        return sum(f.tokens for f in self.files if f.category != NOISE)

    @property
    def noise_tokens(self) -> int:
        return sum(f.tokens for f in self.files if f.category == NOISE)

    @property
    def bytes(self) -> int:
        return sum(f.bytes for f in self.files)

    def by(self, attr: str, files: Iterable[FileStat] | None = None) -> list[tuple[str, int, int]]:
        """Aggregate (key, tokens, file_count) by a FileStat attribute, heaviest first."""
        agg: dict[str, list[int]] = {}
        for f in files if files is not None else self.files:
            key = getattr(f, attr)
            if key is None:
                continue
            a = agg.setdefault(key, [0, 0])
            a[0] += f.tokens
            a[1] += 1
        return sorted(((k, v[0], v[1]) for k, v in agg.items()), key=lambda t: (-t[1], t[0]))

    def directories(self, depth: int = 1) -> list[tuple[str, int, int]]:
        """Token totals per directory prefix of the given depth (files at root count as '.')."""
        agg: dict[str, list[int]] = {}
        for f in self.files:
            parts = f.path.split("/")
            key = "/".join(parts[:depth]) + "/" if len(parts) > depth else "."
            a = agg.setdefault(key, [0, 0])
            a[0] += f.tokens
            a[1] += 1
        return sorted(((k, v[0], v[1]) for k, v in agg.items()), key=lambda t: (-t[1], t[0]))

    def heaviest(self, n: int = 10) -> list[FileStat]:
        return sorted(self.files, key=lambda f: (-f.tokens, f.path))[:n]

    def tree(self) -> dict:
        """Nested dict tree for the HTML treemap."""
        root: dict = {"name": self.name, "children": {}, "tokens": 0}
        for f in self.files:
            node = root
            node["tokens"] += f.tokens
            parts = f.path.split("/")
            for part in parts[:-1]:
                node = node["children"].setdefault(part, {"name": part, "children": {}, "tokens": 0})
                node["tokens"] += f.tokens
            leaf = {
                "name": parts[-1],
                "tokens": f.tokens,
                "path": f.path,
                "cat": f.category,
                "lang": f.language,
                "lines": f.lines,
            }
            if f.noise:
                leaf["noise"] = f.noise
            node["children"][parts[-1]] = leaf

        def finish(node: dict) -> dict:
            if "children" not in node:
                return node
            kids = [finish(c) for c in node["children"].values()]
            kids.sort(key=lambda c: -c["tokens"])
            return {"name": node["name"], "tokens": node["tokens"], "children": kids}

        return finish(root)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "source": self.source,
            "counter": self.counter_label,
            "totals": {
                "files": len(self.files),
                "bytes": self.bytes,
                "tokens": self.tokens,
                "lean_tokens": self.lean_tokens,
                "noise_tokens": self.noise_tokens,
            },
            "categories": [{"category": k, "tokens": t, "files": n} for k, t, n in self.by("category")],
            "noise": [{"reason": k, "tokens": t, "files": n} for k, t, n in self.by("noise")],
            "languages": [{"language": k, "tokens": t, "files": n} for k, t, n in self.by("language")],
            "files": [f.to_dict() for f in sorted(self.files, key=lambda f: (-f.tokens, f.path))],
        }


def _git_files(root: Path) -> list[str] | None:
    """Tracked plus untracked-but-not-ignored files, or None if root is not a git work tree."""
    if shutil.which("git") is None:
        return None
    try:
        top = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if top.returncode != 0:
            return None
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    files = [p for p in out.stdout.decode("utf-8", "replace").split("\0") if p]
    return sorted(set(files))


def _walk_files(root: Path, skip_dirs: set[str]) -> list[str]:
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs and not d.endswith(".egg-info"))
        rel = os.path.relpath(dirpath, root)
        for name in sorted(filenames):
            p = name if rel == "." else os.path.join(rel, name)
            found.append(p.replace(os.sep, "/"))
    return found


def discover(root: Path, use_git: bool = True, skip_dirs: set[str] | None = None) -> list[str]:
    """List candidate files (POSIX relative paths)."""
    skip = DEFAULT_SKIP_DIRS if skip_dirs is None else skip_dirs
    if use_git:
        files = _git_files(root)
        if files is not None:
            return [f for f in files if (root / f).is_file()]
    return _walk_files(root, skip)


def _matches_any(path: str, patterns: list[str]) -> bool:
    from fnmatch import fnmatch

    for pat in patterns:
        pat = pat.rstrip("/")
        if fnmatch(path, pat) or fnmatch(path, pat + "/*") or path.startswith(pat + "/"):
            return True
        if "/" not in pat and any(fnmatch(part, pat) for part in path.split("/")):
            return True
    return False


def weigh_file(root: Path, rel: str, counter: TokenCounter = estimate_tokens) -> FileStat:
    full = root / rel
    try:
        size = full.stat().st_size
        with open(full, "rb") as fh:
            raw = fh.read(MAX_READ_BYTES + 1)
    except OSError:
        size, raw = 0, b""
    is_binary = b"\0" in raw[:BINARY_SNIFF]
    if is_binary:
        c = classify(rel, binary=True)
        return FileStat(rel, size, 0, 0, c.category, c.language)
    sampled = False
    if len(raw) > MAX_READ_BYTES:
        raw = raw[:SAMPLE_BYTES]
        sampled = True
    text = raw.decode("utf-8", "replace")
    tokens = counter(text)
    lines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
    chars = len(text)
    if sampled and raw:
        scale = size / len(raw)
        tokens = int(tokens * scale)
        lines = int(lines * scale)
        chars = int(chars * scale)
    c = classify(rel, head=text[:4096], tokens=tokens, lines=lines, chars=chars)
    return FileStat(rel, size, tokens, lines, c.category, c.language, c.noise, sampled)


def scan(
    path: str | os.PathLike,
    counter: TokenCounter = estimate_tokens,
    counter_label: str = "",
    use_git: bool = True,
    exclude: list[str] | None = None,
    include_binary: bool = True,
    name: str | None = None,
    jobs: int | None = None,
) -> RepoStat:
    """Weigh every file under path and return a RepoStat."""
    root = Path(path).resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"not a directory: {path}")
    rels = discover(root, use_git=use_git)
    if exclude:
        rels = [r for r in rels if not _matches_any(r, exclude)]
    workers = jobs or min(16, (os.cpu_count() or 2) * 2)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        stats = list(pool.map(lambda r: weigh_file(root, r, counter), rels))
    if not include_binary:
        stats = [s for s in stats if s.category != BINARY]
    return RepoStat(name=name or root.name, root=str(root), files=stats, counter_label=counter_label)


def is_remote(target: str) -> bool:
    t = target.strip()
    return t.startswith(("https://", "http://", "git@", "ssh://")) or t.startswith("gh:")


def normalize_remote(target: str) -> tuple[str, str]:
    """Return (clone_url, display_name) for a remote target like gh:owner/repo or a URL."""
    t = target.strip().rstrip("/")
    if t.startswith("gh:"):
        t = "https://github.com/" + t[3:]
    if t.startswith("https://github.com/"):
        parts = t[len("https://github.com/") :].split("/")
        if len(parts) >= 2:
            owner, repo = parts[0], parts[1]
            if repo.endswith(".git"):
                repo = repo[:-4]
            return f"https://github.com/{owner}/{repo}.git", f"{owner}/{repo}"
    name = t.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return t, name


class RemoteCheckout:
    """Context manager: shallow-clone a remote repo into a temp dir."""

    def __init__(self, target: str):
        self.url, self.name = normalize_remote(target)
        self.dir: str | None = None

    def __enter__(self) -> Path:
        if shutil.which("git") is None:
            raise RuntimeError("git is needed to scan a remote repository")
        self.dir = tempfile.mkdtemp(prefix="repoweight-")
        dest = os.path.join(self.dir, "repo")
        proc = subprocess.run(
            ["git", "clone", "--quiet", "--depth", "1", self.url, dest], capture_output=True, text=True
        )
        if proc.returncode != 0:
            _rmtree(self.dir)
            raise RuntimeError(f"git clone failed for {self.url}: {proc.stderr.strip()}")
        return Path(dest)

    def __exit__(self, *exc: object) -> None:
        if self.dir:
            _rmtree(self.dir)


def _rmtree(path: str) -> None:
    """Remove a directory tree, including read-only files git leaves on Windows."""
    import stat

    def retry(func, p, *_):  # type: ignore[no-untyped-def]
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    else:
        shutil.rmtree(path, onerror=retry)
