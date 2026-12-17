from xml.etree import ElementTree as ET

import pytest

from repoweight.badge import render_badge
from repoweight.cli import main


@pytest.mark.parametrize(
    ("tokens", "color"), [(200_000, "#4c1"), (200_001, "#dfb317"), (1_000_001, "#e05d44")]
)
def test_badge_is_svg_with_fit_color(tokens, color):
    svg = ET.fromstring(render_badge(tokens))
    assert svg.tag == "{http://www.w3.org/2000/svg}svg"
    assert color in ET.tostring(svg, encoding="unicode")
    assert "tokens" in svg.attrib["aria-label"]


def test_badge_command_writes_lean_and_total(sample, tmp_path):
    out = tmp_path / "badge.svg"
    assert main(["badge", str(sample), "--no-git", "-o", str(out)]) == 0
    lean = ET.parse(out).getroot().attrib["aria-label"]
    assert main(["badge", str(sample), "--no-git", "--total", "-o", str(out)]) == 0
    assert ET.parse(out).getroot().attrib["aria-label"] != lean
