"""Every metric of ``metrics.yaml``, computed from the five public documents. This is the only module
with metric formulas. The dashboard, the tests and the read-out all call ``evaluate``.

Each formula is a function registered under the metric's name. ``check_registry`` fails when the
yaml and the registry disagree in either direction.
"""
from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
METRICS_YAML = ROOT / "metrics.yaml"
SINCE_LIVE = "since live_since"

REGISTRY: dict[str, Callable[[Context], float | None]] = {}


def metric(name: str):
    def deco(fn):
        REGISTRY[name] = fn
        return fn
    return deco


def load_definitions(path: Path = METRICS_YAML) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def definitions_sha256(path: Path = METRICS_YAML) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_registry(defs: dict | None = None) -> tuple[set[str], set[str]]:
    """Names in the yaml without a formula, and formulas without a yaml entry."""
    defs = defs or load_definitions()
    names = {m["name"] for m in defs["metrics"]}
    return names - set(REGISTRY), set(REGISTRY) - names


def _ts(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


@dataclass
class Context:
    docs: dict[str, dict]
    book: str = "all"
    period: str = SINCE_LIVE
    now: dt.datetime | None = None
    traffic: dict | None = None
    _cache: dict = field(default_factory=dict)

    # period bounds as ISO dates, end inclusive, None for open
    def bounds(self) -> tuple[str | None, str | None]:
        if self.period == SINCE_LIVE:
            return self.docs["summary"].get("live_since"), None
        for e in self.docs["epochs"]["rows"]:
            if e["name"] == self.period:
                return e["start"], e["end"]
        raise KeyError(f"unknown period {self.period!r}")

    def _in(self, date: str) -> bool:
        lo, hi = self.bounds()
        return (lo is None or date >= lo) and (hi is None or date <= hi)

    def rows(self) -> list[dict]:
        rows = self.docs["trades"]["rows"]
        if self.book != "all":
            rows = [r for r in rows if r["book"] == self.book]
        return [r for r in rows if self._in(r["closed_at"][:10])]

    def all_book_rows(self) -> list[dict]:
        rows = self.docs["trades"]["rows"]
        return rows if self.book == "all" else [r for r in rows if r["book"] == self.book]

    def points(self) -> list[dict]:
        return [p for p in self.docs["equity"]["books"][self.book] if self._in(p["t"][:10])]

    def base(self) -> float:
        start = self.docs["summary"]["books"][self.book]["start_equity"]
        if self.period == SINCE_LIVE:
            return float(start)
        lo, _ = self.bounds()
        before = [p for p in self.docs["equity"]["books"][self.book] if p["t"][:10] < lo]
        return float(before[-1]["equity"]) if before else float(start)

    def days(self) -> list[dict]:
        return [d for d in self.docs["daily"]["books"][self.book] if self._in(d["date"])]


def _pnl(ctx: Context) -> list[float]:
    return [float(r["pnl_usdt"]) for r in ctx.rows()]


def _share(ctx: Context, pred) -> float | None:
    rows = ctx.rows()
    return 100 * sum(1 for r in rows if pred(r)) / len(rows) if rows else None


def _drawdowns(ctx: Context) -> list[tuple[float, float]]:
    """(fall in USDT, fall in percent of the running peak) at every equity point of the period."""
    series = [ctx.base()] + [float(p["equity"]) for p in ctx.points()]
    peak = series[0]
    out = []
    for v in series:
        peak = max(peak, v)
        out.append((peak - v, 100 * (peak - v) / peak if peak else 0.0))
    return out


@metric("return_pct")
def return_pct(ctx: Context) -> float | None:
    pts = ctx.points()
    last = float(pts[-1]["equity"]) if pts else ctx.base()
    b = ctx.base()
    return 100 * (last - b) / b if b else None


@metric("trades")
def trades(ctx: Context) -> float:
    return float(sum(d["trades"] for d in ctx.days()))


@metric("win_rate_pct")
def win_rate_pct(ctx: Context) -> float | None:
    return _share(ctx, lambda r: r["pnl_usdt"] > 0)


@metric("profit_factor")
def profit_factor(ctx: Context) -> float | None:
    p = _pnl(ctx)
    loss = -sum(x for x in p if x < 0)
    return sum(x for x in p if x > 0) / loss if loss > 0 else None


@metric("avg_win_usdt")
def avg_win_usdt(ctx: Context) -> float | None:
    w = [x for x in _pnl(ctx) if x > 0]
    return sum(w) / len(w) if w else None


@metric("avg_loss_usdt")
def avg_loss_usdt(ctx: Context) -> float | None:
    v = [x for x in _pnl(ctx) if x < 0]
    return sum(v) / len(v) if v else None


@metric("avg_pct_margin")
def avg_pct_margin(ctx: Context) -> float | None:
    rows = ctx.rows()
    return sum(float(r["pct_margin"]) for r in rows) / len(rows) if rows else None


@metric("closed_today_usdt")
def closed_today_usdt(ctx: Context) -> float:
    today = ctx.docs["summary"]["as_of"][:10]
    return float(sum(d["pnl_usdt"] for d in ctx.days() if d["date"] == today))


@metric("closed_today_pct")
def closed_today_pct(ctx: Context) -> float | None:
    pts = ctx.points()
    last = float(pts[-1]["equity"]) if pts else ctx.base()
    c = closed_today_usdt(ctx)
    return 100 * c / (last - c) if last - c else None


@metric("max_dd_pct")
def max_dd_pct(ctx: Context) -> float:
    return max(d[1] for d in _drawdowns(ctx))


@metric("max_dd_usdt")
def max_dd_usdt(ctx: Context) -> float:
    return max(d[0] for d in _drawdowns(ctx))


@metric("adjusted_share_pct")
def adjusted_share_pct(ctx: Context) -> float | None:
    return _share(ctx, lambda r: bool(r["adjusted"]))


@metric("high_leverage_share_pct")
def high_leverage_share_pct(ctx: Context) -> float | None:
    return _share(ctx, lambda r: float(r["leverage"]) > 25)


@metric("freshness_minutes")
def freshness_minutes(ctx: Context) -> float:
    now = ctx.now or dt.datetime.now(dt.UTC)
    return (now - _ts(ctx.docs["summary"]["as_of"])).total_seconds() / 60


@metric("listing_completeness_pct")
def listing_completeness_pct(ctx: Context) -> float | None:
    summary_trades = ctx.docs["summary"]["books"][ctx.book]["trades"]
    cutoff = _ts(ctx.docs["summary"]["as_of"]) - dt.timedelta(minutes=ctx.docs["trades"].get("delay_minutes", 0))
    hidden = sum(1 for p in ctx.docs["equity"]["books"][ctx.book][1:] if _ts(p["t"]) > cutoff)
    expected = summary_trades - hidden
    return 100 * len(ctx.all_book_rows()) / expected if expected > 0 else None


@metric("visits_per_day")
def visits_per_day(ctx: Context) -> float | None:
    t = ctx.traffic or {}
    return t.get("visits_per_day") if t.get("status") == "measured" else None


@metric("page_load_p75_ms")
def page_load_p75_ms(ctx: Context) -> float | None:
    t = ctx.traffic or {}
    return t.get("page_load_p75_ms") if t.get("status") == "measured" else None


def status(value: float | None, direction: str, limit: float | None) -> str:
    if value is None:
        return "no data"
    if limit is None:
        return "reported"
    breach = value > limit if direction == "down" else value < limit
    return "breach" if breach else "ok"


def evaluate(docs: dict[str, dict], book: str = "all", period: str = SINCE_LIVE, now: dt.datetime | None = None,
             traffic: dict | None = None, defs: dict | None = None) -> list[dict[str, Any]]:
    """One record per yaml metric: definition fields, value (2 decimals), status and the publisher's figure."""
    defs = defs or load_definitions()
    missing, extra = check_registry(defs)
    if missing or extra:
        raise RuntimeError(f"metrics.yaml and metrics.py disagree: missing {sorted(missing)}, extra {sorted(extra)}")
    ctx = Context(docs, book, period, now, traffic)
    published = docs["summary"]["books"].get(book, {}) if period == SINCE_LIVE else {}
    out = []
    for m in defs["metrics"]:
        v = REGISTRY[m["name"]](ctx)
        v = None if v is None else round(float(v), 2)
        pub = published.get(m["name"])
        out.append({
            **{k: m[k] for k in ("name", "role", "formula", "source_document", "source_key", "direction", "guardrail_limit")},
            "value": v,
            "status": status(v, m["direction"], m["guardrail_limit"]),
            "publisher_value": pub,
            "matches_publisher": None if pub is None or v is None else abs(round(float(pub), 2) - v) < 0.005,
        })
    return out


def periods(docs: dict[str, dict]) -> list[str]:
    return [SINCE_LIVE] + [e["name"] for e in docs["epochs"]["rows"]]


def books(docs: dict[str, dict]) -> list[str]:
    return list(docs["summary"]["books"].keys())
