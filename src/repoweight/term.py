"""Terminal report."""

from __future__ import annotations

import os
import sys

from .classify import BINARY, CONFIG, DATA, DOCS, NOISE, SOURCE, TEST
from .diet import Rule, saved
from .scan import RepoStat
from .windows import Window, fit, human

CAT_COLOR = {
    SOURCE: "38;5;75",
    TEST: "38;5;141",
    DOCS: "38;5;114",
    CONFIG: "38;5;180",
    DATA: "38;5;109",
    NOISE: "38;5;203",
    BINARY: "38;5;244",
}


class Style:
    def __init__(self, color: bool):
        self.color = color

    def __call__(self, text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.color else text

    def bold(self, t: str) -> str:
        return self(t, "1")

    def dim(self, t: str) -> str:
        return self(t, "2")

    def red(self, t: str) -> str:
        return self(t, "38;5;203")

    def green(self, t: str) -> str:
        return self(t, "38;5;114")

    def yellow(self, t: str) -> str:
        return self(t, "38;5;221")

    def cyan(self, t: str) -> str:
        return self(t, "38;5;75")


def use_color(mode: str = "auto", stream=None) -> bool:
    if mode == "always":
        return True
    if mode == "never" or os.environ.get("NO_COLOR"):
        return False
    stream = stream or sys.stdout
    return hasattr(stream, "isatty") and stream.isatty() and os.environ.get("TERM") != "dumb"


def bar(frac: float, width: int = 24) -> str:
    """A unicode bar with eighth-block resolution, clipped to width."""
    frac = max(0.0, min(frac, 1.0))
    eighths = int(round(frac * width * 8))
    full, rem = divmod(eighths, 8)
    partial = " ▏▎▍▌▋▊▉"[rem] if rem else ""
    return ("█" * full + partial).ljust(width)


def _pct(f: float) -> str:
    if f < 1:
        return f"{f * 100:.0f}%"
    return f"{f:.1f}×" if f < 10 else f"{f:.0f}×"


def report(
    repo: RepoStat,
    windows: list[Window],
    rules: list[Rule],
    top: int = 10,
    color: bool = False,
    width: int = 24,
    html_path: str | None = None,
) -> str:
    s = Style(color)
    total = repo.tokens or 1
    lean = repo.tokens - saved(rules)
    out: list[str] = []
    w = out.append

    w("")
    w(
        f"  {s.bold('repoweight')}  {s.cyan(repo.name)}  "
        f"{s.dim('·')}  {len(repo.files):,} files  {s.dim('·')}  "
        f"{s.bold(human(repo.tokens) + ' tokens')}  {s.dim('(' + repo.counter_label + ')')}"
    )
    w("")

    # Context fit
    w("  " + s.bold("CONTEXT FIT") + s.dim("   whole repo vs. after the diet"))
    for win in windows:
        f_all, f_lean = fit(repo.tokens, win.tokens), fit(lean, win.tokens)
        mark = (
            s.green("✓ fits")
            if f_all <= 1
            else (s.yellow("✓ after diet") if f_lean <= 1 else s.red("✗ too big"))
        )
        b = bar(f_all, width)
        filled = s.red(b) if f_all > 1 else (s.yellow(b) if f_all > 0.6 else s.green(b))
        over = s.dim(f"{_pct(f_all):>5} → {_pct(f_lean):>5}")
        w(f"  {win.label:>5}  {filled} {over}  {mark}  {s.dim(win.examples)}")
    w("")

    # Categories
    w("  " + s.bold("WHERE THE TOKENS GO"))
    for cat, tok, n in repo.by("category"):
        if tok == 0 and cat == BINARY:
            continue
        b = s(bar(tok / total, width), CAT_COLOR.get(cat, "0"))
        w(f"  {cat:>7}  {b} {human(tok):>7}  {tok / total * 100:4.1f}%  {s.dim(f'{n:,} files')}")
    w("")

    # Directories
    w("  " + s.bold("HEAVIEST DIRECTORIES"))
    for d, tok, n in repo.directories(1)[:top]:
        label = d if d != "." else s.dim("(root files)")
        w(f"  {human(tok):>7}  {s.dim(bar(tok / total, 12))}  {label}  {s.dim(f'{n:,} files')}")
    w("")

    # Files
    w("  " + s.bold("HEAVIEST FILES"))
    for f in repo.heaviest(top):
        tag = s.red(f"[{f.noise}]") if f.noise else s.dim(f"[{f.category}]")
        w(f"  {human(f.tokens):>7}  {f.path}  {tag}")
    w("")

    # Diet
    if rules:
        cut = saved(rules)
        w("  " + s.bold("DIET") + s.dim(f"   {len(rules)} ignore rules hide noise agents rarely need"))
        for r in rules[: min(top, 8)]:
            w(f"  {s.red(('-' + human(r.tokens)).rjust(7))}  {r.pattern}  {s.dim(r.reason)}")
        if len(rules) > 8:
            w(s.dim(f"  {'':>7}  … and {len(rules) - 8} more"))
        w("")
        w(
            f"  {s.bold(human(repo.tokens))} → {s.green(s.bold(human(lean)))} tokens  "
            f"({s.green(f'-{cut / total * 100:.0f}%')})   "
            f"{s.dim('run')} repoweight diet --write cursor,claude {s.dim('to apply')}"
        )
    else:
        w("  " + s.green("No obvious noise found. This repo is already lean."))
    if html_path:
        w("")
        w(f"  {s.dim('Interactive treemap:')} {html_path}")
    w("")
    return "\n".join(out)
