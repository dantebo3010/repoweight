"""Fast, dependency-free token estimation.

The estimator mimics how modern byte-pair-encoding tokenizers (such as
OpenAI's o200k/cl100k and Anthropic's tokenizer) split text: it pre-splits on
the same kinds of boundaries (words with a leading space, short digit groups,
punctuation runs, whitespace runs) and then charges each piece by length.
Constants were calibrated against tiktoken's o200k_base on a mixed corpus
of source code, Markdown, JSON and YAML (see scripts/calibrate.py). Install
tiktoken and pass --exact for exact counts.
"""

from __future__ import annotations

import re
from collections.abc import Callable

_PIECE = re.compile(
    r"'(?:s|t|re|ve|m|ll|d)\b"  # English contractions
    r"| ?[^\W\d_]+"  # words, optionally with one leading space
    r"| ?\d{1,3}"  # digits are split into groups of at most three
    r"| ?[^\s\w]+"  # punctuation runs
    r"|\s+",  # whitespace runs
    re.UNICODE,
)

# Calibrated constants (see scripts/calibrate.py).
_WORD_FREE = 8  # word pieces up to this many chars usually map to one token
_WORD_STEP = 6.0  # each further run of this many chars costs one more token
_PUNCT_STEP = 4.0
_SPACE_STEP = 40
_CJK_PER_TOKEN = 1.25

TokenCounter = Callable[[str], int]


def _is_cjk(ch: str) -> bool:
    o = ord(ch)
    return (
        0x3040 <= o <= 0x30FF
        or 0x3400 <= o <= 0x4DBF
        or 0x4E00 <= o <= 0x9FFF
        or 0xAC00 <= o <= 0xD7AF
        or 0xF900 <= o <= 0xFAFF
    )


def estimate_tokens(text: str) -> int:
    """Estimate how many LLM tokens text uses. Pure Python, no deps."""
    if not text:
        return 0
    n = 0.0
    for m in _PIECE.finditer(text):
        p = m.group()
        first = p[0]
        if p.isspace():
            n += 1 + (len(p) - 1) // _SPACE_STEP
            continue
        core = p[1:] if first == " " else p
        c0 = core[0]
        if c0.isdigit():
            n += 1
        elif c0.isalpha() or c0 == "'":
            if not core.isascii():
                cjk = sum(1 for ch in core if _is_cjk(ch))
                if cjk:
                    n += cjk / _CJK_PER_TOKEN + max(0, len(core) - cjk) / _WORD_STEP + 0.5
                    continue
                n += 1 + max(0, len(core) - 3) / 3.0
                continue
            ln = len(core)
            n += 1 if ln <= _WORD_FREE else 1 + (ln - _WORD_FREE) / _WORD_STEP
        else:
            n += 1 + (len(core) - 1) / _PUNCT_STEP
    return int(round(n))


def tiktoken_counter(encoding: str = "o200k_base") -> TokenCounter:
    """Return an exact counter backed by tiktoken (raises ImportError if missing)."""
    import tiktoken  # type: ignore[import-not-found]

    enc = tiktoken.get_encoding(encoding)

    def count(text: str) -> int:
        return len(enc.encode(text, disallowed_special=()))

    return count


def get_counter(exact: bool = False) -> tuple[TokenCounter, str]:
    """Pick a counter. Returns (counter, label)."""
    if exact:
        return tiktoken_counter(), "exact, tiktoken o200k_base"
    return estimate_tokens, "estimated, about ±5%"
