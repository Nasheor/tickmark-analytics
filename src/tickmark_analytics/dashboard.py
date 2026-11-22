"""Self-serve dashboard: one static HTML file with the metric tree, the equity and drawdown chart, the
daily table and the guardrail status, for every book and period.

Every number is computed by ``metrics.evaluate`` from the same ``metrics.yaml`` whose sha256 the footer
prints. The book and period selectors are plain JavaScript over JSON embedded in the page, so the page
loads no external script, stylesheet or font. It is written to ``site/dashboard.html`` and not deployed.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
from pathlib import Path

import jinja2
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from . import __version__, fixtures, metrics

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "dashboard.html"
TEMPLATES = Path(__file__).resolve().parent / "templates"


def _svg(points: list[dict], base: float, title: str) -> str:
    """Equity line and drawdown area as an inline SVG without metadata, so the output is byte-stable."""
    plt.rcParams.update({"svg.hashsalt": "tickmark-analytics", "svg.fonttype": "none", "font.family": "sans-serif"})
    eq = [base] + [float(p["equity"]) for p in points]
    peak, dd = eq[0], []
    for v in eq:
        peak = max(peak, v)
        dd.append(-100 * (peak - v) / peak if peak else 0.0)
    x = list(range(len(eq)))
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7.2, 3.6), sharex=True, gridspec_kw={"height_ratios": [2.2, 1]})
    a1.plot(x, eq, color="#1f5f8b", linewidth=1.4)
    a1.set_ylabel("equity, USDT")
    a1.set_title(title, fontsize=10, loc="left")
    a2.fill_between(x, dd, 0, color="#b5473a", alpha=0.5, linewidth=0)
    a2.set_ylabel("drawdown, %")
    a2.set_xlabel("equity point")
    for a in (a1, a2):
        a.grid(alpha=0.25)
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    buf = io.StringIO()
    fig.savefig(buf, format="svg", metadata={"Date": None, "Creator": None})
    plt.close(fig)
    s = buf.getvalue()
    s = re.sub(r"<\?xml[^>]*\?>\s*", "", s)
    s = re.sub(r"<!DOCTYPE[^>]*>\s*", "", s)
    s = re.sub(r"<metadata>.*?</metadata>\s*", "", s, flags=re.DOTALL)
    return s.strip()


def build(docs: dict[str, dict], now: dt.datetime, traffic: dict | None, mode: str) -> str:
    defs = metrics.load_definitions()
    views: dict[str, dict] = {}
    charts: dict[str, str] = {}
    for book in metrics.books(docs):
        for period in metrics.periods(docs):
            key = f"{book}|{period}"
            rows = metrics.evaluate(docs, book, period, now, traffic, defs)
            ctx = metrics.Context(docs, book, period, now, traffic)
            views[key] = {"metrics": rows, "daily": ctx.days()}
            charts[key] = _svg(ctx.points(), ctx.base(), f"{book}, {period}")
    ns = defs["north_star"]
    first = f"{ns['book']}|{metrics.SINCE_LIVE}"
    payload = json.dumps({"views": views}, sort_keys=True, ensure_ascii=False).replace("</", "<\\/")
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATES)), autoescape=True,
                             undefined=jinja2.StrictUndefined, keep_trailing_newline=True)
    return env.get_template("dashboard.html.j2").render(
        mode=mode,
        as_of=docs["summary"]["as_of"],
        checked_at=now.strftime("%Y-%m-%d %H:%M UTC"),
        books=metrics.books(docs),
        periods=metrics.periods(docs),
        first=first,
        first_view=views[first],
        north_star=next(r for r in views[first]["metrics"] if r["name"] == ns["name"]),
        charts=charts,
        payload=payload,
        yaml_sha256=metrics.definitions_sha256(),
        version=__version__,
        traffic_note=("Site-health metrics read results/traffic.json." if traffic else
                      "Site-health metrics are empty in fixture mode. With --docs-dir they read results/traffic.json."),
    )


def run(fixture: bool = True, docs_dir: Path | None = None, out: Path = OUT) -> Path:
    if fixture:
        docs = fixtures.load()
        now = dt.datetime.fromisoformat(fixtures.NOW.replace("Z", "+00:00"))
        traffic, mode = None, "fixture, synthetic documents with made-up numbers"
    else:
        docs = fixtures.load(Path(docs_dir))
        now = dt.datetime.now(dt.UTC)
        tp = ROOT / "results" / "traffic.json"
        traffic = json.loads(tp.read_text(encoding="utf-8")) if tp.exists() else None
        mode = f"documents from {Path(docs_dir).name}"
    html = build(docs, now, traffic, mode)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    return out
