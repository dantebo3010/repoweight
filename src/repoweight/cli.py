"""Command-line interface: repoweight [scan|diet|pack] TARGET."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import tempfile
import webbrowser
from collections.abc import Iterator, Sequence
from pathlib import Path

from . import __version__
from .diet import FORMATS, IGNORE_FILES, build_rules, merge_claude_settings, merge_ignore_file, render, saved
from .scan import RemoteCheckout, RepoStat, is_remote, scan
from .tokens import get_counter
from .windows import human, parse_tokens, windows_with

COMMANDS = ("scan", "diet", "pack", "badge", "diff")


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "target",
        nargs="?",
        default=".",
        help="local path, GitHub URL, or gh:owner/repo (default: current directory)",
    )
    p.add_argument("--exact", action="store_true", help="count exactly with tiktoken (pip install tiktoken)")
    p.add_argument(
        "--exclude", action="append", default=[], metavar="GLOB", help="skip paths matching GLOB (repeatable)"
    )
    p.add_argument("--no-git", action="store_true", help="walk the filesystem instead of using git ls-files")
    p.add_argument(
        "--min-rule",
        type=parse_tokens,
        default=500,
        metavar="TOKENS",
        help="smallest noise rule worth suggesting (default 500)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repoweight",
        description="See how much your repo weighs in LLM tokens, what is wasting context, "
        "and how to fit it in any context window.",
    )
    parser.add_argument("--version", action="version", version=f"repoweight {__version__}")
    sub = parser.add_subparsers(dest="command")

    s = sub.add_parser("scan", help="weigh a repo (default command)")
    _add_common(s)
    s.add_argument(
        "--html",
        nargs="?",
        const="repoweight.html",
        default=None,
        metavar="FILE",
        help="write the interactive treemap report (default file: repoweight.html)",
    )
    s.add_argument("--open", action="store_true", help="write the HTML report and open it in a browser")
    s.add_argument("--json", action="store_true", help="print machine-readable JSON instead of the report")
    s.add_argument("--top", type=int, default=10, help="rows per section (default 10)")
    s.add_argument(
        "--window",
        action="append",
        default=[],
        type=parse_tokens,
        metavar="TOKENS",
        help="add a custom context window, e.g. 64k (repeatable)",
    )
    s.add_argument(
        "--fail-above",
        type=parse_tokens,
        default=None,
        metavar="TOKENS",
        help="exit 1 if the lean repo (after the diet) is heavier than TOKENS; for CI",
    )
    s.add_argument("--color", choices=("auto", "always", "never"), default="auto")

    d = sub.add_parser("diet", help="print or write ignore rules that hide token noise")
    _add_common(d)
    d.add_argument("--format", choices=sorted(FORMATS), default="gitignore")
    d.add_argument(
        "--write",
        default=None,
        metavar="TOOLS",
        help="comma-separated: cursor,aider,gemini,codeium,continue,claude. Merges into existing files.",
    )

    b = sub.add_parser("badge", help="write a token weight SVG badge")
    _add_common(b)
    b.add_argument(
        "-o", "--output", default="repoweight.svg", help="output SVG path (default: repoweight.svg)"
    )
    b.add_argument("--total", action="store_true", help="show raw tokens instead of tokens after the diet")

    p = sub.add_parser("pack", help="pack the most useful files into one prompt under a budget")
    _add_common(p)
    p.add_argument(
        "--budget",
        type=parse_tokens,
        default=parse_tokens("100k"),
        metavar="TOKENS",
        help="token budget for the packed file (default 100k)",
    )
    p.add_argument("--format", choices=("markdown", "xml"), default="markdown")
    p.add_argument("--tests", action="store_true", help="allow test files in the pack")
    p.add_argument("-o", "--output", default=None, help="write to FILE instead of stdout")
    diff = sub.add_parser("diff", help="explain context growth between two Git commits")
    diff.add_argument("base", nargs="?", help="base commit, tag or branch")
    diff.add_argument("head", nargs="?", default="HEAD", help="head commit (default: HEAD)")
    diff.add_argument("--repo", type=Path, default=Path("."), help="local Git repo")
    diff.add_argument(
        "--profile",
        choices=("tracked", "gitignore", "cursor", "aider", "gemini"),
        default="gitignore",
        help="committed rule profile",
    )
    diff.add_argument("--merge-base", action="store_true", help="compare from the common ancestor")
    diff.add_argument("--base-manifest", type=Path, help="JSON array of base paths to count")
    diff.add_argument("--head-manifest", type=Path, help="JSON array of head paths to count")
    diff.add_argument("--exact", action="store_true", help="use the optional exact tokenizer")
    diff.add_argument("--json", action="store_true", help="print the versioned JSON report")
    diff.add_argument("--budget-file", type=Path, help="evaluate versioned JSON path budgets")
    diff.add_argument("--html", type=Path, help="write an interactive offline report")
    diff.add_argument("--demo", action="store_true", help="show the bundled real example without Git access")
    diff.add_argument("--top", type=int, default=12, help="maximum terminal rows")
    diff.add_argument(
        "--fail-above-delta", type=parse_tokens, help="exit 1 if measured growth exceeds this limit"
    )
    return parser


@contextlib.contextmanager
def _target(target: str) -> Iterator[tuple[Path, str, str]]:
    if is_remote(target):
        co = RemoteCheckout(target)
        with co as path:
            yield path, co.name, co.url
    else:
        path = Path(target).expanduser()
        if not path.exists():
            raise FileNotFoundError(f"no such path: {target}")
        yield path, path.resolve().name, str(path.resolve())


def _scan(args: argparse.Namespace, path: Path, name: str, source: str) -> RepoStat:
    counter, label = get_counter(args.exact)
    repo = scan(
        path, counter=counter, counter_label=label, use_git=not args.no_git, exclude=args.exclude, name=name
    )
    repo.source = source
    return repo


def cmd_scan(args: argparse.Namespace) -> int:
    from .html import render_html
    from .term import report, use_color

    windows = windows_with(args.window)
    with _target(args.target) as (path, name, source):
        repo = _scan(args, path, name, source)
    rules = build_rules(repo, args.min_rule)

    html_path = args.html
    if args.open and not html_path:
        html_path = os.path.join(tempfile.gettempdir(), f"repoweight-{name.replace('/', '-')}.html")
    if html_path:
        Path(html_path).write_text(render_html(repo, windows, rules), encoding="utf-8")

    if args.json:
        data = repo.to_dict()
        data["diet"] = {
            "rules": [r.__dict__ for r in rules],
            "saved_tokens": saved(rules),
            "lean_tokens": repo.tokens - saved(rules),
        }
        data["windows"] = [
            {
                "label": w.label,
                "tokens": w.tokens,
                "fits": repo.tokens <= w.tokens,
                "fits_after_diet": repo.tokens - saved(rules) <= w.tokens,
            }
            for w in windows
        ]
        print(json.dumps(data, indent=2))
    else:
        shown = os.path.abspath(html_path) if html_path else None
        print(report(repo, windows, rules, top=args.top, color=use_color(args.color), html_path=shown))
        if not html_path:
            print("  Add --open for the interactive treemap.\n")
    if args.open and html_path:
        webbrowser.open(Path(html_path).resolve().as_uri())

    if args.fail_above is not None:
        lean = repo.tokens - saved(rules)
        if lean > args.fail_above:
            print(
                f"repoweight: {human(lean)} tokens after diet exceeds the limit of {human(args.fail_above)}",
                file=sys.stderr,
            )
            return 1
    return 0


def cmd_diet(args: argparse.Namespace) -> int:
    with _target(args.target) as (path, name, source):
        repo = _scan(args, path, name, source)
        rules = build_rules(repo, args.min_rule)
        if not args.write:
            fmt = "gitignore" if args.format in IGNORE_FILES else args.format
            sys.stdout.write(render(rules, fmt, repo))
            print(
                f"repoweight: {len(rules)} rules hide {human(saved(rules))} of {human(repo.tokens)} tokens",
                file=sys.stderr,
            )
            return 0
        if is_remote(args.target):
            print("repoweight: --write needs a local path", file=sys.stderr)
            return 2
        tools = [t.strip() for t in args.write.split(",") if t.strip()]
        unknown = [t for t in tools if t not in IGNORE_FILES and t != "claude"]
        if unknown:
            print(
                f"repoweight: unknown tool(s) for --write: {', '.join(unknown)} "
                f"(choose from {', '.join((*IGNORE_FILES, 'claude'))})",
                file=sys.stderr,
            )
            return 2
        root = path.resolve()
        for tool in tools:
            if tool == "claude":
                target = root / ".claude" / "settings.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                old = target.read_text(encoding="utf-8") if target.exists() else ""
                target.write_text(merge_claude_settings(old, rules), encoding="utf-8")
            else:
                target = root / IGNORE_FILES[tool]
                old = target.read_text(encoding="utf-8") if target.exists() else ""
                target.write_text(merge_ignore_file(old, rules, repo), encoding="utf-8")
            print(f"wrote {target.relative_to(root).as_posix()}")
        print(
            f"repoweight: {len(rules)} rules hide {human(saved(rules))} tokens "
            f"({human(repo.tokens)} -> {human(repo.tokens - saved(rules))})",
            file=sys.stderr,
        )
    return 0


def cmd_badge(args: argparse.Namespace) -> int:
    from .badge import render_badge

    with _target(args.target) as (path, name, source):
        repo = _scan(args, path, name, source)
        tokens = repo.tokens if args.total else repo.tokens - saved(build_rules(repo, args.min_rule))
    Path(args.output).write_text(render_badge(tokens), encoding="utf-8")
    return 0


def cmd_pack(args: argparse.Namespace) -> int:
    from .pack import pack

    counter, _ = get_counter(args.exact)
    with _target(args.target) as (path, name, source):
        repo = _scan(args, path, name, source)
        packed = pack(repo, args.budget, include_tests=args.tests, fmt=args.format, counter=counter)
    if args.output:
        Path(args.output).write_text(packed.text, encoding="utf-8")
    else:
        sys.stdout.write(packed.text)
    print(
        f"repoweight: packed {len(packed.files)} of {len(repo.files)} files into "
        f"{human(packed.tokens)} tokens (budget {human(packed.budget)})"
        + (f" -> {args.output}" if args.output else ""),
        file=sys.stderr,
    )
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    from importlib.resources import files

    from .contextbudget import load_rules
    from .contextdiff import compare, load_manifest
    from .contextreport import html, terminal

    title = "Context Diff"
    if args.demo:
        if args.budget_file:
            raise ValueError("--budget-file requires Git snapshots; it cannot be used with --demo")
        if args.base is not None or args.base_manifest or args.head_manifest or args.exact or args.merge_base:
            raise ValueError("--demo uses pinned commits and fixed measurement settings")
        resource = files("repoweight").joinpath("examples", "context-demo.json")
        report = json.loads(resource.read_text(encoding="utf-8"))
        title = "Flask · release comparison"
        report["threshold"] = args.fail_above_delta
        report["over_budget"] = args.fail_above_delta is not None and report["delta"] > args.fail_above_delta
    else:
        if not args.base:
            raise ValueError("provide BASE [HEAD], or use --demo")
        counter, label = get_counter(args.exact)
        report = compare(
            args.repo,
            args.base,
            args.head,
            counter,
            label,
            profile=args.profile,
            base_manifest=load_manifest(args.base_manifest),
            head_manifest=load_manifest(args.head_manifest),
            merge_base=args.merge_base,
            threshold=args.fail_above_delta,
            budget_rules=load_rules(args.budget_file),
        )
        title = args.repo.resolve().name
    if args.html:
        args.html.write_text(html(report, title), encoding="utf-8")
        print(f"Wrote {args.html}", file=sys.stderr)
    print(json.dumps(report, indent=2) if args.json else terminal(report, max(0, args.top)))
    return int(report["over_budget"] or any(rule["violated"] for rule in report.get("budget_rules", ())))


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or (argv[0] not in COMMANDS and argv[0] not in ("-h", "--help", "--version")):
        argv = ["scan"] + argv
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf is not None:
            with contextlib.suppress(Exception):
                reconf(encoding="utf-8")
    args = build_parser().parse_args(argv)
    try:
        return {"scan": cmd_scan, "diet": cmd_diet, "pack": cmd_pack, "badge": cmd_badge, "diff": cmd_diff}[
            args.command
        ](args)
    except (FileNotFoundError, NotADirectoryError, RuntimeError, ImportError, ValueError) as exc:
        print(f"repoweight: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
