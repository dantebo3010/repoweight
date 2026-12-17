from repoweight.classify import classify
from repoweight.diet import build_rules
from repoweight.html import render_html
from repoweight.scan import scan
from repoweight.windows import windows_with


def test_reports_are_detected_as_generated_noise(sample, tmp_path):
    repo = scan(sample, use_git=False)
    html = render_html(repo, windows_with(), build_rules(repo))
    c = classify("docs/report.html", head=html[:4096], tokens=50_000, lines=10, chars=len(html))
    assert c.noise in ("generated", "minified")
