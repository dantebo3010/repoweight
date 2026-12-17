import pytest

from repoweight.windows import WINDOWS, fit, human, parse_tokens, windows_with


@pytest.mark.parametrize(
    "value,expected",
    [
        ("8192", 8192),
        ("8k", 8000),
        ("200K", 200_000),
        ("1.5M", 1_500_000),
        ("1m", 1_000_000),
        ("128_000", 128_000),
        ("1,000", 1000),
        (" 32k ", 32_000),
        (42, 42),
    ],
)
def test_parse_tokens(value, expected):
    assert parse_tokens(value) == expected


@pytest.mark.parametrize("bad", ["", "abc", "12g", "k", "-5k"])
def test_parse_tokens_rejects_garbage(bad):
    with pytest.raises(ValueError):
        parse_tokens(bad)


@pytest.mark.parametrize(
    "n,expected",
    [
        (0, "0"),
        (950, "950"),
        (1000, "1K"),
        (1234, "1.2K"),
        (12_345, "12K"),
        (1_000_000, "1M"),
        (1_240_000, "1.24M"),
        (2_000_000, "2M"),
    ],
)
def test_human(n, expected):
    assert human(n) == expected


def test_windows_are_sorted_and_include_common_sizes():
    sizes = [w.tokens for w in WINDOWS]
    assert sizes == sorted(sizes)
    assert 200_000 in sizes and 1_000_000 in sizes


def test_windows_with_custom_sizes_dedupes():
    ws = windows_with([64_000, 200_000])
    sizes = [w.tokens for w in ws]
    assert sizes.count(200_000) == 1
    assert 64_000 in sizes
    assert sizes == sorted(sizes)
    assert next(w for w in ws if w.tokens == 64_000).examples == "custom"


def test_fit():
    assert fit(100_000, 200_000) == 0.5
    assert fit(400_000, 200_000) == 2.0
