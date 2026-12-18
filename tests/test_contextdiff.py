from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from repoweight.cli import main
from repoweight.contextdiff import compare, load_manifest
from repoweight.contextreport import html

pytestmark = pytest.mark.skipif(not shutil.which("git"), reason="Git required")


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "commit.gpgSign", "false")
    git(root, "config", "core.autocrlf", "false")
    return root


def write(repo, path, text):
    full = repo / path
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(text.encode())


def commit(repo, label):
    git(repo, "add", "-f", ".")
    git(repo, "commit", "-qm", label)
    return git(repo, "rev-parse", "HEAD")


def run(repo, base, head="HEAD", **kw):
    return compare(repo, base, head, lambda text: len(text.split()), "test words", **kw)


def test_nested_rules_negation_and_rule_only_change(repo):
    write(repo, "api/.gitignore", "*.txt\n!keep.txt\n")
    write(repo, "api/drop.txt", "never seen")
    write(repo, "api/keep.txt", "still counted")
    write(repo, "app.md", "present")
    base = commit(repo, "one")
    write(repo, "api/.gitignore", "!keep.txt\n")
    head = commit(repo, "two")
    report = run(repo, base, head)
    changes = {row["path"]: row for row in report["changes"]}
    row = changes["api/drop.txt"]
    assert row["kind"] == "scope"
    assert row["before"]["rule"] == {"file": "api/.gitignore", "line": 1, "pattern": "*.txt"}
    assert row["after"]["rule"] is None
    assert row["scope_delta"] == row["delta"] == 2
    assert "api/keep.txt" not in changes
    assert report["delta"] == report["content_delta"] + report["scope_delta"]


def test_profile_overlay_reconciles_scope_and_content(repo):
    write(repo, ".gitignore", "*.tmp")
    write(repo, ".cursorignore", "draft.py\n")
    write(repo, "draft.py", "two tokens")
    write(repo, "drop.tmp", "ignored by git")
    base = commit(repo, "base")
    write(repo, ".cursorignore", "!draft.py\n")
    write(repo, "draft.py", "now there are four")
    commit(repo, "head")
    report = run(repo, base, profile="cursor", threshold=2)
    row = next(row for row in report["changes"] if row["path"] == "draft.py")
    assert row["before"]["rule"] == {"file": ".cursorignore", "line": 1, "pattern": "draft.py"}
    assert row["delta"] == 4 and row["content_delta"] == row["scope_delta"] == 2
    assert report["over_budget"]
    assert run(repo, base, profile="gitignore")["scope_delta"] == 0


def test_manifests_rename_limits_and_dirty_tree(repo):
    write(repo, "old.py", "one two three")
    write(repo, "twin.py", "one two three")
    write(repo, "data.bin", "abc\0def")
    write(repo, "long.txt", "a " * 32)
    base = commit(repo, "base")
    (repo / "old.py").rename(repo / "new.py")
    git(repo, "rm", "--cached", "old.py")
    head = commit(repo, "head")
    write(repo, "new.py", "dirty tree is never read")
    report = run(
        repo,
        base,
        head,
        base_manifest={"old.py", "twin.py", "missing"},
        head_manifest={"new.py", "long.txt", "data.bin"},
        cap=32,
    )
    row = next(row for row in report["changes"] if row["kind"] == "rename")
    assert row["before"]["path"] == "old.py"
    assert row["after"]["path"] == "new.py"
    assert row["delta"] == 0 and row["after"]["tokens"] == 3
    assert report["scope_delta"] == -3
    assert report["coverage"]["base_manifest_missing"] == ["missing"]
    assert report["head"]["unmeasured_in_scope"] == {"binary": 1, "large blob": 1}
    assert report["coverage"]["distinct_blobs_measured"] == 2


def test_directory_exclusion_and_manifest_validation(repo, tmp_path):
    write(repo, ".gitignore", "hidden/\n!hidden/file.py\n")
    write(repo, "hidden/file.py", "one two three")
    base = commit(repo, "initial")
    report = run(repo, base)
    assert report["head"]["scopes"] == {"ignored": 1, "included": 1}
    path = tmp_path / "m.json"
    path.write_text('["../file"]')
    with pytest.raises(ValueError, match="manifest"):
        load_manifest(path)


def test_merge_base_and_missing_ref(repo):
    write(repo, "a.md", "initial")
    base = commit(repo, "first")
    write(repo, "a.md", "base changed")
    unshared = commit(repo, "second")
    git(repo, "switch", "--detach", base)
    write(repo, "a.md", "candidate changed too")
    head = commit(repo, "third")
    assert run(repo, unshared, head, merge_base=True)["base"]["commit"] == base
    with pytest.raises(ValueError, match="cannot resolve"):
        run(repo, "--help", head)


def test_json_cli_gate_and_serialization(repo, tmp_path, capsys):
    write(repo, "file.py", "small")
    base = commit(repo, "initial")
    write(repo, "file.py", "a much longer example that should cross the configured budget")
    head = commit(repo, "head")
    page = tmp_path / "report.html"
    assert (
        main(
            [
                "diff",
                base,
                head,
                "--repo",
                str(repo),
                "--json",
                "--html",
                str(page),
                "--fail-above-delta",
                "0",
            ]
        )
        == 1
    )
    report = json.loads(capsys.readouterr().out)
    assert report["schema"] == "repoweight.context-diff.v1"
    assert report["over_budget"] and report["delta"] > 0
    assert "Change map" in page.read_text()
    assert "</script><img" not in html(report, title="</script><img onerror=alert(1)>")
    assert r"\u003c/script\u003e" in html(report, title="</script>")


def test_noise_reason_preserved_for_changed_lockfile(repo):
    write(repo, "uv.lock", "old dependency pin")
    base = commit(repo, "old lock")
    write(repo, "uv.lock", "old dependency pin plus another entry")
    head = commit(repo, "updated lock")
    report = run(repo, base, head)
    row = report["changes"][0]
    assert row["delta"] == 3
    assert row["before"]["noise_reason"] == row["after"]["noise_reason"] == "lockfile"
    assert row["after"]["category"] == "noise"


def test_bundled_demo_preserves_lockfile_evidence():
    from importlib.resources import files

    raw = files("repoweight").joinpath("examples", "context-demo.json").read_text(encoding="utf-8")
    demo = json.loads(raw)
    lock = next(row for row in demo["changes"] if row["path"] == "uv.lock")
    assert lock["after"]["noise_reason"] == "lockfile"
    assert lock["delta"] == 60_375
    assert demo["delta"] == 60_899
