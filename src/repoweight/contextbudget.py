"""Path-scoped policy for measured Git context."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Rule:
    path: str
    max_growth: int | None = None
    max_tokens: int | None = None

    def matches(self, path: str) -> bool:
        return self.path == "." or path == self.path or path.startswith(self.path + "/")


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate budget key {key!r}")
        result[key] = value
    return result


def load_rules(path: Path | None) -> tuple[Rule, ...]:
    if path is None:
        return ()
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, ValueError) as exc:
        raise ValueError(f"budget file {path}: {exc}") from exc
    if (
        not isinstance(value, dict)
        or set(value) != {"version", "rules"}
        or type(value["version"]) is not int
        or value["version"] != 1
    ):
        raise ValueError("budget file must contain version: 1 and rules")
    if not isinstance(value["rules"], list) or not value["rules"]:
        raise ValueError("budget rules must be a nonempty list")
    rules = {}
    for index, entry in enumerate(value["rules"], 1):
        if (
            not isinstance(entry, dict)
            or "path" not in entry
            or not {"max_growth", "max_tokens"} & entry.keys()
            or entry.keys() - {"path", "max_growth", "max_tokens"}
        ):
            raise ValueError(f"budget rule {index} needs path and at least one supported limit")
        prefix = entry["path"]
        if (
            not isinstance(prefix, str)
            or not prefix
            or chr(92) in prefix
            or any(ord(c) < 32 or ord(c) == 127 for c in prefix)
            or (prefix != "." and any(p in ("", ".", "..") for p in prefix.split("/")))
        ):
            raise ValueError(f"budget rule {index}: path must be a normalized repo-relative path or '.'")
        if prefix in rules:
            raise ValueError(f"duplicate budget path {prefix!r}")
        for key in ("max_growth", "max_tokens"):
            if key in entry and (type(entry[key]) is not int or not 0 <= entry[key] <= 2**53 - 1):
                raise ValueError(f"budget rule {index}: {key} must be an integer from 0 to 2^53 - 1")
        rules[prefix] = Rule(**entry)
    return tuple(rules.values())


def evaluate(rules: tuple[Rule, ...], before: dict[str, int], after: dict[str, int]) -> list[dict]:
    results = []
    for rule in rules:
        base = [tokens for path, tokens in before.items() if rule.matches(path)]
        head = [tokens for path, tokens in after.items() if rule.matches(path)]
        if not base and not head:
            raise ValueError(f"budget path {rule.path!r} matched neither Git snapshot")
        total = sum(head)
        base_total = sum(base)
        delta = total - base_total
        violated = []
        if rule.max_growth is not None and delta > rule.max_growth:
            violated.append("max_growth")
        if rule.max_tokens is not None and total > rule.max_tokens:
            violated.append("max_tokens")
        results.append(
            {
                "path": rule.path,
                "base_tokens": base_total,
                "head_tokens": total,
                "delta": delta,
                "max_growth": rule.max_growth,
                "max_tokens": rule.max_tokens,
                "violated": violated,
            }
        )
    return results
