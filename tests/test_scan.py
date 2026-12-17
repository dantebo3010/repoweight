import importlib
from pathlib import Path

import pytest

from repoweight.scan import discover, is_remote, normalize_remote, scan

from .conftest import write

scan_mod = importlib.import_module("repoweight.scan")


def by_path(repo):
    return {f.path: f for f in repo.files}


def test_scan_counts_and_classifies(sample):
    repo = scan(sample, use_git=False)
    files = by_path(repo)
    assert files["src/app/main.py"].category == "source"
    assert files["package-lock.json"].noise == "lockfile"
    assert files["vendor/lib/vendored.js"].noise == "vendored"
    assert files["static/app.min.js"].noise == "minified"
    assert files["src/app/__snapshots__/main.snap"].noise == "snapshot"
    assert files["CHANGELOG.md"].noise == "changelog"
    assert files["data/big.csv"].noise == "large data"
    assert files["src/app/proto_pb2.py"].noise == "generated"
    assert files["image.png"].category == "binary"
    assert files["image.png"].tokens == 0
    assert repo.tokens == repo.lean_tokens + repo.noise_tokens
    assert repo.noise_tokens > repo.lean_tokens


def test_paths_are_posix(sample):
    repo = scan(sample, use_git=False)
    assert all("\\" not in f.path for f in repo.files)
    assert "src/app/util.py" in by_path(repo)


def test_walk_skips_default_dirs(sample):
    write(sample, "node_modules/left-pad/index.js", "module.exports = 1\n")
    write(sample, ".venv/lib/site.py", "x = 1\n")
    write(sample, "pkg.egg-info/PKG-INFO", "Name: pkg\n")
    paths = discover(sample, use_git=False)
    assert not any(p.startswith(("node_modules/", ".venv/", "pkg.egg-info/")) for p in paths)


def test_git_respects_gitignore(git_sample):
    paths = discover(git_sample, use_git=True)
    assert "src/app/main.py" in paths
    assert ".gitignore" in paths
    assert not any(p.startswith("ignored_dir/") for p in paths)
    assert "debug.log" not in paths


def test_git_includes_untracked_files(git_sample):
    write(git_sample, "new_module.py", "print('new')\n")
    assert "new_module.py" in discover(git_sample)


def test_falls_back_to_walk_outside_git(sample):
    assert "src/app/main.py" in discover(sample, use_git=True)


def test_exclude_globs(sample):
    repo = scan(sample, use_git=False, exclude=["docs", "*.csv", "vendor/"])
    paths = by_path(repo)
    assert not any(p.startswith(("docs/", "vendor/")) for p in paths)
    assert "data/big.csv" not in paths
    assert "src/app/main.py" in paths


def test_large_files_are_sampled(sample, monkeypatch):
    monkeypatch.setattr(scan_mod, "MAX_READ_BYTES", 10_000)
    monkeypatch.setattr(scan_mod, "SAMPLE_BYTES", 5_000)
    write(sample, "docs/huge.md", "word " * 20_000)
    f = by_path(scan(sample, use_git=False))["docs/huge.md"]
    assert f.estimated
    assert 15_000 <= f.tokens <= 25_000


def test_directories_and_tree_totals(sample):
    repo = scan(sample, use_git=False)
    dirs = dict((d, t) for d, t, _ in repo.directories(1))
    assert "src/" in dirs and "." in dirs
    assert sum(dirs.values()) == repo.tokens
    tree = repo.tree()
    assert tree["tokens"] == repo.tokens
    kids = tree["children"]
    assert kids == sorted(kids, key=lambda c: -c["tokens"])


def test_to_dict_shape(sample):
    d = scan(sample, use_git=False, name="demo").to_dict()
    assert d["name"] == "demo"
    assert d["totals"]["tokens"] == sum(f["tokens"] for f in d["files"])
    assert {c["category"] for c in d["categories"]} >= {"source", "noise", "docs"}
    assert any(n["reason"] == "lockfile" for n in d["noise"])


def test_scan_rejects_missing_dir(tmp_path):
    with pytest.raises(NotADirectoryError):
        scan(tmp_path / "nope")


def test_heaviest_is_sorted(sample):
    top = scan(sample, use_git=False).heaviest(5)
    assert [f.tokens for f in top] == sorted((f.tokens for f in top), reverse=True)


@pytest.mark.parametrize(
    "target,remote",
    [
        ("https://github.com/a/b", True),
        ("gh:a/b", True),
        ("git@github.com:a/b.git", True),
        (".", False),
        ("/tmp/x", False),
        ("src", False),
    ],
)
def test_is_remote(target, remote):
    assert is_remote(target) is remote


@pytest.mark.parametrize(
    "target,url,name",
    [
        ("gh:pallets/flask", "https://github.com/pallets/flask.git", "pallets/flask"),
        ("https://github.com/pallets/flask", "https://github.com/pallets/flask.git", "pallets/flask"),
        ("https://github.com/pallets/flask.git", "https://github.com/pallets/flask.git", "pallets/flask"),
        (
            "https://github.com/pallets/flask/tree/main/src",
            "https://github.com/pallets/flask.git",
            "pallets/flask",
        ),
        ("https://gitlab.com/group/proj.git", "https://gitlab.com/group/proj.git", "proj"),
        ("git@github.com:a/b.git", "git@github.com:a/b.git", "b"),
    ],
)
def test_normalize_remote(target, url, name):
    assert normalize_remote(target) == (url, name)


def test_remote_clone_of_local_repo(git_sample, tmp_path):
    # file:// URLs exercise the clone path without network access.
    url = Path(git_sample).resolve().as_uri()
    with scan_mod.RemoteCheckout(url) as path:
        repo = scan(path)
        assert "src/app/main.py" in by_path(repo)
    assert not path.exists()
