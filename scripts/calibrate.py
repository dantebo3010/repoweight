"""Compare repoweight's estimator with tiktoken on a corpus of files.

Usage: python scripts/calibrate.py PATH [PATH ...]   (needs tiktoken)
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from repoweight.tokens import estimate_tokens, tiktoken_counter  # noqa: E402

exact = tiktoken_counter()
by_ext: dict = {}
for root in sys.argv[1:]:
    for f in pathlib.Path(root).rglob("*"):
        if ".git" in f.parts or not f.is_file():
            continue
        size = f.stat().st_size
        if size > 400_000 or size == 0:
            continue
        try:
            text = f.read_text("utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        ext = f.suffix or f.name
        e, x = estimate_tokens(text), exact(text)
        agg = by_ext.setdefault(ext, [0, 0, 0])
        agg[0] += e
        agg[1] += x
        agg[2] += 1
tot_e = sum(v[0] for v in by_ext.values())
tot_x = sum(v[1] for v in by_ext.values())
for ext, (e, x, n) in sorted(by_ext.items(), key=lambda kv: -kv[1][1])[:20]:
    print(f"{ext:12} files={n:5} est={e:9} exact={x:9} ratio={e / max(x, 1):.3f}")
print(f"TOTAL est={tot_e} exact={tot_x} ratio={tot_e / max(tot_x, 1):.3f}")
