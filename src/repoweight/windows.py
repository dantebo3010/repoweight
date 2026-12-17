"""Context window sizes and helpers for parsing token amounts like '200k'."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Window:
    tokens: int
    label: str
    examples: str


# Common context-window tiers. Examples are illustrative; pass --window to add your own.
WINDOWS: tuple[Window, ...] = (
    Window(8_192, "8K", "small local models"),
    Window(32_768, "32K", "local models (Qwen, Mistral)"),
    Window(128_000, "128K", "Llama 3.x, DeepSeek, GPT-4o class"),
    Window(200_000, "200K", "Claude Sonnet / Opus"),
    Window(256_000, "256K", "Grok, Qwen3-Coder"),
    Window(400_000, "400K", "GPT-5 class"),
    Window(1_000_000, "1M", "Gemini, Claude 1M, GPT-4.1"),
    Window(2_000_000, "2M", "Grok 4 Fast, Gemini long context"),
)

_AMOUNT = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([kKmM]?)\s*$")


def parse_tokens(value: str | int) -> int:
    """Parse '200k', '1.5M', '8192' into an int number of tokens."""
    if isinstance(value, int):
        return value
    m = _AMOUNT.match(value.replace("_", "").replace(",", ""))
    if not m:
        raise ValueError(f"not a token amount: {value!r} (try 8k, 200k, 1M)")
    num = float(m.group(1))
    mult = {"": 1, "k": 1_000, "m": 1_000_000}[m.group(2).lower()]
    return int(num * mult)


def human(n: int | float) -> str:
    """Compact human-readable number: 950, 12.3K, 1.24M."""
    n = float(n)
    if abs(n) >= 1_000_000:
        s = f"{n / 1_000_000:.2f}".rstrip("0").rstrip(".")
        return s + "M"
    if abs(n) >= 10_000:
        return f"{n / 1_000:.0f}K"
    if abs(n) >= 1_000:
        s = f"{n / 1_000:.1f}".rstrip("0").rstrip(".")
        return s + "K"
    return f"{int(n)}"


def windows_with(extra: list[int] | None = None) -> list[Window]:
    ws = list(WINDOWS)
    for t in extra or []:
        if all(w.tokens != t for w in ws):
            ws.append(Window(t, human(t), "custom"))
    return sorted(ws, key=lambda w: w.tokens)


def fit(tokens: int, window: int) -> float:
    """Fraction of the window the given tokens would fill (can exceed 1)."""
    return tokens / window if window else float("inf")
