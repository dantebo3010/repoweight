"""Render a self-contained token weight badge."""

from .windows import human


def render_badge(tokens: int) -> str:
    label = "repo weight"
    value = f"{human(tokens)} tokens"
    left = round(len(label) * 6.5 + 12)
    right = round(len(value) * 6.5 + 12)
    color = "#4c1" if tokens <= 200_000 else "#dfb317" if tokens <= 1_000_000 else "#e05d44"
    width = left + right
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" '
        f'role="img" aria-label="{label}: {value}">\n'
        f"  <title>{label}: {value}</title>\n"
        f'  <clipPath id="r"><rect width="{width}" height="20" rx="3"/></clipPath>\n'
        f'  <g clip-path="url(#r)"><path fill="#555" d="M0 0h{left}v20H0z"/>'
        f'<path fill="{color}" d="M{left} 0h{right}v20H{left}z"/></g>\n'
        f'  <g fill="#fff" text-anchor="middle" font-family="Verdana, sans-serif" font-size="11">\n'
        f'    <text x="{left / 2:g}" y="14">{label}</text>\n'
        f'    <text x="{left + right / 2:g}" y="14">{value}</text>\n'
        "  </g>\n</svg>\n"
    )
