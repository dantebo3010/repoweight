"""Classify files into categories and spot context noise.

Noise is content that costs a lot of tokens but rarely helps a coding agent:
lockfiles, minified bundles, generated code, snapshots, vendored code, large
data files and test fixtures.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass

SOURCE = "source"
TEST = "test"
DOCS = "docs"
CONFIG = "config"
DATA = "data"
NOISE = "noise"
BINARY = "binary"

CATEGORIES = (SOURCE, TEST, DOCS, CONFIG, DATA, NOISE, BINARY)

# Noise reasons, in display order.
LOCKFILE = "lockfile"
MINIFIED = "minified"
GENERATED = "generated"
VENDORED = "vendored"
SNAPSHOT = "snapshot"
FIXTURE = "fixture"
BIGDATA = "large data"
ASSET = "asset"
HISTORY = "changelog"
LEGAL = "license text"

NOISE_REASONS = (LOCKFILE, MINIFIED, GENERATED, VENDORED, SNAPSHOT, FIXTURE, BIGDATA, ASSET, HISTORY, LEGAL)

HISTORY_STEMS = {"changelog", "changes", "history", "news", "releases", "release-notes", "release_notes"}
LEGAL_STEMS = {
    "license",
    "licence",
    "copying",
    "notice",
    "third_party_notices",
    "thirdpartynotices",
    "third-party-notices",
    "licenses",
}
BIG_HISTORY_TOKENS = 5_000
BIG_LEGAL_TOKENS = 3_000

LOCKFILES = {
    "package-lock.json",
    "npm-shrinkwrap.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lock",
    "bun.lockb",
    "poetry.lock",
    "pipfile.lock",
    "pdm.lock",
    "uv.lock",
    "cargo.lock",
    "gemfile.lock",
    "composer.lock",
    "go.sum",
    "mix.lock",
    "pubspec.lock",
    "podfile.lock",
    "packages.lock.json",
    "flake.lock",
    "gradle.lockfile",
    "deno.lock",
    "conda-lock.yml",
    "package.resolved",
    ".terraform.lock.hcl",
    "renv.lock",
    "manifest.toml",
    "paket.lock",
}

SOURCE_EXT = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".scala": "Scala",
    ".swift": "Swift",
    ".m": "Objective-C",
    ".mm": "Objective-C",
    ".c": "C",
    ".h": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".hh": "C++",
    ".cs": "C#",
    ".fs": "F#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".lua": "Lua",
    ".dart": "Dart",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".erl": "Erlang",
    ".hs": "Haskell",
    ".ml": "OCaml",
    ".clj": "Clojure",
    ".r": "R",
    ".jl": "Julia",
    ".zig": "Zig",
    ".nim": "Nim",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".fish": "Shell",
    ".ps1": "PowerShell",
    ".sql": "SQL",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".astro": "Astro",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "SCSS",
    ".less": "Less",
    ".proto": "Protobuf",
    ".graphql": "GraphQL",
    ".gql": "GraphQL",
    ".sol": "Solidity",
    ".tf": "Terraform",
    ".hcl": "HCL",
    ".nix": "Nix",
    ".el": "Emacs Lisp",
    ".vim": "Vim script",
    ".pl": "Perl",
    ".pm": "Perl",
    ".v": "V",
    ".mojo": "Mojo",
    ".cu": "CUDA",
    ".ipynb": "Jupyter",
}
DOCS_EXT = {
    ".md": "Markdown",
    ".mdx": "Markdown",
    ".rst": "reStructuredText",
    ".txt": "Text",
    ".adoc": "AsciiDoc",
    ".org": "Org",
    ".tex": "TeX",
}
CONFIG_EXT = {
    ".toml": "TOML",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".ini": "INI",
    ".cfg": "INI",
    ".conf": "Config",
    ".json": "JSON",
    ".jsonc": "JSON",
    ".json5": "JSON",
    ".xml": "XML",
    ".gradle": "Gradle",
    ".properties": "Properties",
    ".env": "Env",
    ".editorconfig": "Config",
    ".lock": "Lockfile",
}
DATA_EXT = {
    ".csv": "CSV",
    ".tsv": "TSV",
    ".jsonl": "JSONL",
    ".ndjson": "JSONL",
    ".parquet": "Parquet",
    ".sql.gz": "SQL",
    ".geojson": "GeoJSON",
    ".log": "Log",
    ".har": "HAR",
}
ASSET_EXT = {".svg": "SVG", ".map": "Source map"}
CONFIG_NAMES = {
    "dockerfile",
    "makefile",
    "justfile",
    "procfile",
    "rakefile",
    "gemfile",
    "vagrantfile",
    "cmakelists.txt",
    "license",
    "licence",
    "copying",
    "notice",
    "codeowners",
    ".gitignore",
    ".gitattributes",
    ".dockerignore",
    ".npmrc",
    ".nvmrc",
    ".python-version",
    ".prettierrc",
    ".eslintrc",
    ".babelrc",
}

VENDOR_DIRS = {
    "vendor",
    "vendors",
    "third_party",
    "third-party",
    "thirdparty",
    "node_modules",
    "bower_components",
    "external",
    "deps",
    "_vendor",
    "site-packages",
}
FIXTURE_DIRS = {
    "fixtures",
    "fixture",
    "testdata",
    "test_data",
    "test-data",
    "__fixtures__",
    "golden",
    "goldens",
    "testfiles",
    "corpus",
    "samples",
}
SNAPSHOT_DIRS = {"__snapshots__", "snapshots", "__screenshots__"}
TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "e2e", "testing", "integration_tests"}
DOC_DIRS = {"docs", "doc", "documentation", "website", "site", "examples", "example"}

_TEST_NAME = re.compile(
    r"(^test_.*\.py$|_test\.(py|go|rb|exs|dart|rs|cpp|c)$|\.(test|spec)\.[cm]?[jt]sx?$|Tests?\.(java|kt|cs|swift)$|_spec\.rb$)"
)
_GENERATED_NAME = re.compile(
    r"(_pb2(_grpc)?\.pyi?$|\.pb\.(go|cc|h)$|\.pb\.gw\.go$|_generated\.|\.generated\.|\.g\.dart$|\.freezed\.dart$|\.designer\.(cs|vb)$|\.g\.cs$|_gen\.go$|\.gen\.[jt]s$)"
)
_GENERATED_MARK = re.compile(
    r"(@generated\b(?!-)|DO NOT EDIT|Code generated by|auto-?generated (file|code|by)|"
    r"automatically generated|this file (is|was) (auto-?)?generated|generated by .* do not (edit|modify))",
    re.IGNORECASE,
)
_COMMENT_START = ("//", "#", "/*", "*", "<!--", "--", ";", '"""', "'''", "%", "{-", "(*")


def looks_generated(head: str) -> bool:
    """True if one of the first comment lines carries a generated-code marker."""
    for line in head.splitlines()[:12]:
        stripped = line.strip()
        if stripped.startswith(_COMMENT_START) and _GENERATED_MARK.search(stripped):
            return True
    return False


_MINIFIED_NAME = re.compile(r"[.-]min\.(js|css|mjs)$|\.bundle\.js$|-bundle\.js$|\.chunk\.js$")

BIG_DATA_TOKENS = 20_000
BIG_FIXTURE_TOKENS = 5_000
BIG_JSON_TOKENS = 40_000
MINIFIED_LINE_LEN = 400


@dataclass(frozen=True)
class Classification:
    category: str
    language: str
    noise: str | None = None


def _ext(name: str) -> str:
    lower = name.lower()
    if lower.endswith(".sql.gz"):
        return ".sql.gz"
    return posixpath.splitext(lower)[1]


def language_of(path: str) -> str:
    name = posixpath.basename(path)
    ext = _ext(name)
    for table in (SOURCE_EXT, DOCS_EXT, CONFIG_EXT, DATA_EXT, ASSET_EXT):
        if ext in table:
            return table[ext]
    if name.lower() in CONFIG_NAMES:
        return name
    return ext[1:].upper() if ext else "Other"


def classify(
    path: str, head: str = "", tokens: int = 0, lines: int = 0, chars: int = 0, binary: bool = False
) -> Classification:
    """Classify one file.

    path is a POSIX-style path relative to the repository root, head is the
    first few KB of text, and tokens/lines/chars describe the whole file.
    """
    name = posixpath.basename(path)
    lname = name.lower()
    ext = _ext(name)
    parts = [p.lower() for p in path.split("/")[:-1]]
    lang = language_of(path)

    if binary:
        return Classification(BINARY, lang)
    if lname in LOCKFILES or (ext == ".lock" and lname != ".lock"):
        return Classification(NOISE, "Lockfile", LOCKFILE)
    if any(p in VENDOR_DIRS for p in parts):
        return Classification(NOISE, lang, VENDORED)
    if ext == ".snap" or any(p in SNAPSHOT_DIRS for p in parts):
        return Classification(NOISE, lang, SNAPSHOT)
    if _MINIFIED_NAME.search(lname):
        return Classification(NOISE, lang, MINIFIED)
    if (
        ext in (".js", ".mjs", ".cjs", ".css", ".json")
        and lines
        and chars / max(lines, 1) > MINIFIED_LINE_LEN
        and chars > 2_000
    ):
        return Classification(NOISE, lang, MINIFIED)
    if ext == ".map" and (lname.endswith(".js.map") or lname.endswith(".css.map")):
        return Classification(NOISE, "Source map", MINIFIED)
    if _GENERATED_NAME.search(lname) or (head and looks_generated(head)):
        return Classification(NOISE, lang, GENERATED)
    if any(p in FIXTURE_DIRS for p in parts) and tokens >= BIG_FIXTURE_TOKENS:
        return Classification(NOISE, lang, FIXTURE)
    if ext in DATA_EXT:
        if tokens >= BIG_DATA_TOKENS:
            return Classification(NOISE, lang, BIGDATA)
        return Classification(DATA, lang)
    if ext == ".json" and tokens >= BIG_JSON_TOKENS:
        return Classification(NOISE, lang, BIGDATA)
    if ext in ASSET_EXT:
        return Classification(NOISE, lang, ASSET)
    stem = posixpath.splitext(lname)[0] if ext in DOCS_EXT or ext == "" else lname
    if stem in HISTORY_STEMS and tokens >= BIG_HISTORY_TOKENS:
        return Classification(NOISE, lang, HISTORY)
    if stem in LEGAL_STEMS and tokens >= BIG_LEGAL_TOKENS:
        return Classification(NOISE, lang, LEGAL)

    if _TEST_NAME.search(name) or any(p in TEST_DIRS for p in parts):
        if ext in (".md", ".rst", ".adoc") and not _TEST_NAME.search(name):
            return Classification(DOCS, lang)
        return Classification(TEST, lang)
    if ext in DOCS_EXT or lname in ("readme", "changelog", "authors", "contributing"):
        return Classification(DOCS, lang)
    if ext in SOURCE_EXT:
        if parts and parts[0] in DOC_DIRS and ext in (".html", ".htm", ".css"):
            return Classification(DOCS, lang)
        return Classification(SOURCE, lang)
    if ext in CONFIG_EXT or lname in CONFIG_NAMES or lname.startswith("."):
        return Classification(CONFIG, lang)
    if parts and parts[0] in DOC_DIRS:
        return Classification(DOCS, lang)
    return Classification(CONFIG if not ext else DATA, lang)
