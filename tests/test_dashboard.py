"""Dashboard (acceptance criterion 10): renders from fixtures, no external script or stylesheet, footer hash
equals the sha256 of metrics.yaml, and the committed page equals a fresh render."""
import hashlib
import re

from tickmark_analytics import dashboard


def _render(tmp_path):
    out = tmp_path / "dashboard.html"
    dashboard.run(fixture=True, out=out)
    return out.read_text(encoding="utf-8")


def test_no_external_script_stylesheet_or_font(tmp_path):
    html = _render(tmp_path)
    assert not re.search(r"<script[^>]+src\s*=", html, re.I)
    assert not re.search(r"<link\b", html, re.I)
    assert not re.search(r"@import|url\(\s*['\"]?(https?:)?//", html, re.I)
    assert not re.search(r"(src|href)\s*=\s*['\"]\s*(https?:)?//", html, re.I)
    urls = set(re.findall(r"https?://[^\s\"'<>)]+", html))
    assert urls <= {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"}, urls


def test_footer_hash_equals_metrics_yaml(tmp_path, repo_root):
    html = _render(tmp_path)
    m = re.search(r'<code id="yaml-sha256">([0-9a-f]{64})</code>', html)
    assert m and m.group(1) == hashlib.sha256((repo_root / "metrics.yaml").read_bytes()).hexdigest()


def test_every_book_and_period_is_embedded(tmp_path):
    html = _render(tmp_path)
    for book in ("all", "book_a", "book_b"):
        for period in ("since live_since", "epoch 1", "epoch 2"):
            assert f'data-key="{book}|{period}"' in html
    assert 'id="ns-value">8.0<' in html


def test_committed_dashboard_is_current(tmp_path, repo_root):
    assert (repo_root / "site" / "dashboard.html").read_text(encoding="utf-8") == _render(tmp_path)
