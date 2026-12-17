import json
import subprocess
import sys

import pytest

from repoweight import __version__
from repoweight.cli import main


def run(capsys, *args):
    code = main(list(args))
    out, err = capsys.readouterr()
    return code, out, err


def test_default_command_is_scan(sample, capsys):
    code, out, _ = run(capsys, str(sample), "--no-git", "--color", "never")
    assert code == 0
    assert "CONTEXT FIT" in out
    assert "HEAVIEST FILES" in out
    assert "package-lock.json" in out
    assert "\033[" not in out


def test_color_always_emits_ansi(sample, capsys):
    _, out, _ = run(capsys, "scan", str(sample), "--no-git", "--color", "always")
    assert "\033[" in out


def test_json_output(sample, capsys):
    code, out, _ = run(capsys, "scan", str(sample), "--no-git", "--json")
    assert code == 0
    data = json.loads(out)
    assert data["totals"]["tokens"] > 0
    assert data["diet"]["lean_tokens"] == data["totals"]["tokens"] - data["diet"]["saved_tokens"]
    assert any(w["label"] == "200K" for w in data["windows"])


def test_custom_window_flag(sample, capsys):
    _, out, _ = run(capsys, "scan", str(sample), "--no-git", "--json", "--window", "64k")
    assert any(w["tokens"] == 64_000 for w in json.loads(out)["windows"])


def test_fail_above(sample, capsys):
    code, _, err = run(capsys, "scan", str(sample), "--no-git", "--json", "--fail-above", "10")
    assert code == 1
    assert "exceeds" in err
    code, _, _ = run(capsys, "scan", str(sample), "--no-git", "--json", "--fail-above", "10M")
    assert code == 0


def test_html_report_written(sample, tmp_path, capsys):
    target = tmp_path / "report.html"
    code, out, _ = run(capsys, "scan", str(sample), "--no-git", "--html", str(target))
    assert code == 0
    html = target.read_text(encoding="utf-8")
    assert "__DATA__" not in html and "__END_SCRIPT__" not in html
    assert '"name":"sample"' in html
    assert "Interactive treemap" in out


def test_exclude_flag(sample, capsys):
    _, out, _ = run(
        capsys,
        "scan",
        str(sample),
        "--no-git",
        "--json",
        "--exclude",
        "*.lock*",
        "--exclude",
        "package-lock.json",
    )
    assert all(f["path"] != "package-lock.json" for f in json.loads(out)["files"])


def test_diet_prints_rules(sample, capsys):
    code, out, err = run(capsys, "diet", str(sample), "--no-git")
    assert code == 0
    assert "/package-lock.json" in out
    assert "rules hide" in err


def test_diet_claude_format(sample, capsys):
    _, out, _ = run(capsys, "diet", str(sample), "--no-git", "--format", "claude")
    assert "Read(./package-lock.json)" in json.loads(out)["permissions"]["deny"]


def test_diet_write_creates_and_merges_files(sample, capsys):
    (sample / ".cursorignore").write_text(".env\n", encoding="utf-8")
    (sample / ".codeiumignore").write_text(".env\n", encoding="utf-8")
    code, out, _ = run(
        capsys, "diet", str(sample), "--no-git", "--write", "cursor,aider,gemini,codeium,continue,claude"
    )
    assert code == 0
    cursor = (sample / ".cursorignore").read_text(encoding="utf-8")
    assert cursor.startswith(".env\n") and "/package-lock.json" in cursor
    assert (sample / ".aiderignore").exists() and (sample / ".geminiignore").exists()
    codeium = (sample / ".codeiumignore").read_text(encoding="utf-8")
    continue_rules = (sample / ".continueignore").read_text(encoding="utf-8")
    assert codeium.startswith(".env\n") and "/package-lock.json" in codeium
    assert "/package-lock.json" in continue_rules
    settings = json.loads((sample / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert "Read(./package-lock.json)" in settings["permissions"]["deny"]
    assert "wrote .claude/settings.json" in out
    # Running again changes nothing.
    run(capsys, "diet", str(sample), "--no-git", "--write", "cursor,codeium,continue")
    assert (sample / ".cursorignore").read_text(encoding="utf-8") == cursor
    assert (sample / ".codeiumignore").read_text(encoding="utf-8") == codeium
    assert (sample / ".continueignore").read_text(encoding="utf-8") == continue_rules


def test_diet_write_rejects_unknown_tool(sample, capsys):
    code, _, err = run(capsys, "diet", str(sample), "--no-git", "--write", "vim")
    assert code == 2
    assert "unknown tool" in err


def test_pack_to_file(sample, tmp_path, capsys):
    out_file = tmp_path / "ctx.md"
    code, _, err = run(capsys, "pack", str(sample), "--no-git", "--budget", "2k", "-o", str(out_file))
    assert code == 0
    assert out_file.read_text(encoding="utf-8").startswith("# sample: packed context")
    assert "packed" in err and "budget 2K" in err


def test_pack_to_stdout(sample, capsys):
    code, out, _ = run(capsys, "pack", str(sample), "--no-git", "--budget", "2k")
    assert code == 0 and "## README.md" in out


def test_missing_path_is_an_error(tmp_path, capsys):
    code, _, err = run(capsys, str(tmp_path / "missing"))
    assert code == 2
    assert "no such path" in err


def test_bad_token_amount_is_usage_error(sample, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["scan", str(sample), "--fail-above", "lots"])
    assert exc.value.code == 2


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_module_entry_point(sample):
    proc = subprocess.run(
        [sys.executable, "-m", "repoweight", str(sample), "--no-git", "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["name"] == "sample"
