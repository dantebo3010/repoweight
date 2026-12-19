from __future__ import annotations

import json

import pytest

from repoweight.cli import main
from repoweight.contextbudget import Rule, evaluate, load_rules
from repoweight.contextreport import html, terminal
from tests.test_contextdiff import commit, repo, run, write  # noqa: F401


def policy(root, rules):
    path = root / "budget.json"
    path.write_text(json.dumps({"version": 1, "rules": rules}), encoding="utf-8")
    return path


def test_budget_matches_a_file_deleted_from_head(repo):  # noqa: F811
    write(repo, "api/old.py", "one two three")
    write(repo, "api/keep.py", "still here")
    base = commit(repo, "initial")
    (repo / "api" / "old.py").unlink()
    commit(repo, "delete old.py")
    rules = load_rules(policy(repo, [{"path": "api/old.py", "max_tokens": 0, "max_growth": 0}]))

    report = run(repo, base, budget_rules=rules)
    (result,) = report["budget_rules"]
    assert result["path"] == "api/old.py"
    assert (result["base_tokens"], result["head_tokens"], result["delta"]) == (3, 0, -3)
    assert result["violated"] == []
    assert not report["over_budget"]


def test_combined_budget_allows_equality_and_reports_both_overruns():
    rules = (Rule("api", max_growth=2, max_tokens=5),)
    before = {"api/main.py": 3}

    (at_limit,) = evaluate(rules, before, {"api/main.py": 5})
    assert at_limit["violated"] == []

    (over_limit,) = evaluate(rules, before, {"api/main.py": 6})
    assert over_limit["violated"] == ["max_growth", "max_tokens"]


def test_scoped_budgets_include_unchanged_files_and_account_for_moves(repo):  # noqa: F811
    write(repo, "api/stable.py", "one two three")
    write(repo, "api/move.py", "seven eight nine")
    write(repo, "api-v2/no.py", "never in api scope")
    base = commit(repo, "initial")
    (repo / "worker").mkdir()
    (repo / "api" / "move.py").rename(repo / "worker" / "move.py")
    commit(repo, "move")
    rules = load_rules(
        policy(
            repo,
            [
                {"path": "worker", "max_growth": 2, "max_tokens": 3},
                {"path": "api", "max_tokens": 2},
                {"path": ".", "max_growth": 0},
            ],
        )
    )
    report = run(repo, base, budget_rules=rules)
    api, worker = report["budget_rules"][1], report["budget_rules"][0]
    assert (api["base_tokens"], api["head_tokens"], api["delta"], api["violated"]) == (
        6,
        3,
        -3,
        ["max_tokens"],
    )
    assert (worker["base_tokens"], worker["head_tokens"], worker["delta"], worker["violated"]) == (
        0,
        3,
        3,
        ["max_growth"],
    )
    assert report["budget_rules"][2]["violated"] == []
    assert report["delta"] == 0 and report["over_budget"]
    assert 'Budget "worker": 0 → 3 (+3) · OVER' in terminal(report)
    assert "Path budgets" in html(report)


@pytest.mark.parametrize(
    "rule",
    [
        {"path": "api", "max_growth": True},
        {"path": "../api", "max_growth": 1},
        {"path": "/api", "max_growth": 1},
        {"path": "api\\worker", "max_growth": 1},
        {"path": "api/", "max_growth": 1},
        {"path": "api", "max_growth": -1},
        {"path": "api", "max_growth": 2**53},
        {"path": "api", "max_tokens": None},
        {"path": "api", "max_groth": 1},
    ],
)
def test_bad_rules_are_not_silently_ignored(tmp_path, rule):
    with pytest.raises(ValueError, match="budget rule"):
        load_rules(policy(tmp_path, [rule]))


def test_duplicate_keys_and_paths_are_errors(tmp_path):
    path = tmp_path / "budget.json"
    path.write_text('{"version":1,"version":1,"rules":[]}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate budget key"):
        load_rules(path)
    with pytest.raises(ValueError, match="duplicate budget path"):
        load_rules(policy(tmp_path, [{"path": ".", "max_tokens": 1}] * 2))


def test_cli_scoped_failure_still_writes_json_and_html(repo, capsys):  # noqa: F811
    write(repo, "api/some.py", "def function():\n    return 12345\n")
    commit(repo, "head")
    policy_file = policy(repo, [{"path": "api", "max_tokens": 0}])
    report_file = repo / "report.html"
    args = [
        "diff",
        "HEAD",
        "--repo",
        str(repo),
        "--budget-file",
        str(policy_file),
        "--json",
        "--fail-above-delta",
        "0",
    ]
    assert main([*args, "--html", str(report_file)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["budget_rules"][0]["violated"] == ["max_tokens"]
    assert report["delta"] == 0 and report["over_budget"]
    assert "Growth budget: 0  ·  within" in terminal(report)
    assert "Path budgets" in report_file.read_text(encoding="utf-8")
    policy(repo, [{"path": "not-a-real-path", "max_tokens": 0}])
    assert main(args) == 2
    assert "matched neither" in capsys.readouterr().err


def test_non_utf8_policy_reports_the_path_without_writing_html(repo, capsys):  # noqa: F811
    write(repo, "api/base.py", "one two three")
    commit(repo, "base")
    policy_file = repo / "invalid-policy.json"
    policy_file.write_bytes(b'{"version": 1, "rules": [{"path": "\xff", "max_tokens": 0}]}')
    report_file = repo / "report.html"

    args = ["diff", "HEAD", "--repo", str(repo), "--budget-file", str(policy_file)]
    assert main([*args, "--html", str(report_file)]) == 2
    assert policy_file.name in capsys.readouterr().err
    assert not report_file.exists()


def test_demo_rejects_policy_without_full_snapshots(tmp_path, capsys):
    file = policy(tmp_path, [{"path": ".", "max_growth": 0}])
    assert main(["diff", "--demo", "--budget-file", str(file)]) == 2
    assert "requires Git snapshots" in capsys.readouterr().err


@pytest.mark.parametrize(
    "limits, expected",
    [
        ({"max_tokens": 6, "max_growth": 3}, []),
        ({"max_tokens": 5, "max_growth": 3}, ["max_tokens"]),
        ({"max_tokens": 6, "max_growth": 2}, ["max_growth"]),
        ({"max_tokens": 5, "max_growth": 2}, ["max_growth", "max_tokens"]),
    ],
)
def test_budget_boundaries_are_inclusive_and_one_over_violates(repo, limits, expected):  # noqa: F811
    write(repo, "api/base.py", "one two three")
    base = commit(repo, "base")
    write(repo, "api/added.py", "four five six")
    commit(repo, "head")

    report = run(repo, base, budget_rules=load_rules(policy(repo, [{"path": "api", **limits}])))
    row = report["budget_rules"][0]

    assert (row["base_tokens"], row["head_tokens"], row["delta"]) == (3, 6, 3)
    assert row["violated"] == expected
