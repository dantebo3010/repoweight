"""Execute the copied workflow's budget step against real Git snapshots."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest

from tests.test_contextdiff import commit, git, repo, write  # noqa: F401

pytestmark = pytest.mark.skipif(
    os.name != "posix" or not all(shutil.which(tool) for tool in ("bash", "git", "repoweight")),
    reason="The example workflow runs with Bash, Git, and the CLI on PATH",
)
WORKFLOW = Path(__file__).resolve().parents[1] / "docs/examples/pr-context-budget.yml"


def step_script() -> str:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    budget = workflow.split("        id: budget\n", 1)[1]
    return dedent(budget.split("        run: |\n", 1)[1].split("      - name:", 1)[0])


@pytest.mark.parametrize(("max_growth", "expected"), [(20, 0), (0, 1), (None, 2)])
def test_base_policy_controls_pr_report(repo, tmp_path, max_growth, expected):  # noqa: F811
    def set_policy(limit):
        write(
            repo,
            "context-budget.json",
            json.dumps({"version": 1, "rules": [{"path": "api.py", "max_growth": limit}]}),
        )

    write(repo, "api.py", "starting\n")
    set_policy(10_000)
    ancestor = commit(repo, "common ancestor")
    if max_growth is None:
        (repo / "context-budget.json").unlink()
    else:
        set_policy(max_growth)
    base = commit(repo, "updated base policy")
    git(repo, "checkout", "-qb", "topic", ancestor)
    set_policy(20_000)
    write(repo, "api.py", "starting with four more words here\n")
    head = commit(repo, "grow source and edit policy")
    output = tmp_path / "step-output"
    output.touch()
    result = subprocess.run(
        ["bash", "-c", step_script()],
        cwd=tmp_path,
        env={
            **os.environ,
            "BASE_SHA": base,
            "HEAD_SHA": head,
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_WORKSPACE": str(repo),
            "GITHUB_OUTPUT": str(output),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == expected, result.stderr
    if expected == 2:
        assert "on the base branch first" in result.stderr
        assert not output.read_text()
        assert not list(tmp_path.glob("repoweight-report.*"))
        return
    report_dir = Path(output.read_text().removeprefix("report=").strip())
    report = json.loads((report_dir / "context-budget.json").read_text())
    assert report["over_budget"] is (expected == 1)
    assert report["budget_rules"][0]["max_growth"] == max_growth
    assert "Path budgets" in (report_dir / "context-budget.html").read_text(encoding="utf-8")


def test_symlinked_base_policy_is_rejected(repo, tmp_path):  # noqa: F811
    write(repo, "api.py", "starting\n")
    write(
        repo,
        "context-budget.json",
        json.dumps({"version": 1, "rules": [{"path": "api.py", "max_growth": 10_000}]}),
    )
    ancestor = commit(repo, "common ancestor")
    (repo / "context-budget.json").unlink()
    (repo / "context-budget.json").symlink_to("api.py")
    base = commit(repo, "symlinked base policy")
    git(repo, "checkout", "-qb", "topic", ancestor)
    write(
        repo,
        "context-budget.json",
        json.dumps({"version": 1, "rules": [{"path": "api.py", "max_growth": 20_000}]}),
    )
    write(repo, "api.py", "starting with four more words here\n")
    head = commit(repo, "grow source and edit policy")
    output = tmp_path / "step-output"
    output.touch()
    result = subprocess.run(
        ["bash", "-c", step_script()],
        cwd=tmp_path,
        env={
            **os.environ,
            "BASE_SHA": base,
            "HEAD_SHA": head,
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_WORKSPACE": str(repo),
            "GITHUB_OUTPUT": str(output),
        },
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert "on the base branch first" in result.stderr
    assert output.read_text(encoding="utf-8") == ""
    assert not list(tmp_path.glob("repoweight-report.*"))
