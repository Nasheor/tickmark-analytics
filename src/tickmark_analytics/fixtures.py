"""Synthetic public documents with known answers.

The five documents (summary, equity, daily, trades, epochs) use the field names of the publisher's
allowlist with made-up numbers. 40 trades close over 20 days, two a day, and the profit and loss follows
a fixed five-trade pattern, so every figure is known by hand:

- pattern 12.50, −5.00, 8.00, −10.00, 4.50 repeated 8 times, so 24 wins, 16 losses, +80.00 in total
- start equity 1,000.00, final equity 1,080.00, return 8.00 %
- the deepest fall is 10.00 from the first peak of 1,015.50, so 0.98 %
- leverage 10, 10, 20, 30, 5 repeated, so 8 of 40 rows above 25
- rows 7 and 23 are marked adjusted
- even rows belong to book_a and odd rows to book_b, each starting at 500.00

``KNOWN`` holds the answers, typed in by hand, and the tests compare ``metrics.py`` against them.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "public_docs"

PNL = [12.50, -5.00, 8.00, -10.00, 4.50]
PCT_MARGIN = [25.0, -10.0, 16.0, -20.0, 9.0]
WORST_PCT_MARGIN = [-3.0, -12.0, -5.0, -22.0, -1.0]
LEVERAGE = [10, 10, 20, 30, 5]
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT"]
ADJUSTED = {7, 23}
START = dt.date(2026, 11, 1)
DAYS = 20
AS_OF = "2026-11-20T13:00:00Z"
NOW = "2026-11-20T13:12:00Z"  # the time of the check in fixture mode
DELAY_MINUTES = 60
LIVE_SINCE = "2026-11-01"
START_EQUITY = {"all": 1000.0, "book_a": 500.0, "book_b": 500.0}

# Answers worked out by hand from the pattern above (all book, since live_since, unless named).
KNOWN = {
    "all": {
        "return_pct": 8.00, "trades": 40, "win_rate_pct": 60.00, "profit_factor": 1.67,
        "avg_win_usdt": 8.33, "avg_loss_usdt": -7.50, "avg_pct_margin": 4.00,
        "closed_today_usdt": -5.50, "closed_today_pct": -0.51,
        "max_dd_pct": 0.98, "max_dd_usdt": 10.00,
        "adjusted_share_pct": 5.00, "high_leverage_share_pct": 20.00,
        "freshness_minutes": 12.00, "listing_completeness_pct": 100.00,
    },
    "all/epoch 1": {"return_pct": 4.00, "trades": 20},
    "all/epoch 2": {"return_pct": 3.85, "trades": 20},
    "book_a": {"return_pct": 8.00, "trades": 20},
    "book_b": {"return_pct": 8.00, "trades": 20},
}


def _iso(d: dt.date, hh: int, mm: int) -> str:
    return f"{d.isoformat()}T{hh:02d}:{mm:02d}:00Z"


def _trade_rows() -> list[dict]:
    rows = []
    for j in range(2 * DAYS):
        day = START + dt.timedelta(days=j // 2)
        k = j % 5
        close = _iso(day, 10, 0) if j % 2 == 0 else _iso(day, 11, 30)
        rows.append({
            "id": f"T{j + 1:03d}",
            "book": "book_a" if j % 2 == 0 else "book_b",
            "symbol": SYMBOLS[k],
            "side": "long" if k in (0, 2, 4) else "short",
            "opened_at": _iso(day, 8, 0) if j % 2 == 0 else _iso(day, 9, 0),
            "closed_at": close,
            "pnl_usdt": PNL[k],
            "pct_margin": PCT_MARGIN[k],
            "worst_pct_margin": WORST_PCT_MARGIN[k],
            "leverage": LEVERAGE[k],
            "adjusted": j in ADJUSTED,
        })
    return rows


def _book_rows(rows: list[dict], book: str) -> list[dict]:
    return rows if book == "all" else [r for r in rows if r["book"] == book]


def build() -> dict[str, dict]:
    """The five documents as dictionaries."""
    rows = _trade_rows()
    equity, daily, summary_books = {}, {}, {}
    for book, start in START_EQUITY.items():
        br = _book_rows(rows, book)
        eq = round(start, 2)
        points = [{"t": f"{LIVE_SINCE}T00:00:00Z", "equity": eq}]
        for r in br:
            eq = round(eq + r["pnl_usdt"], 2)
            points.append({"t": r["closed_at"], "equity": eq})
        equity[book] = points
        days = []
        for d in range(DAYS):
            date = (START + dt.timedelta(days=d)).isoformat()
            today = [r for r in br if r["closed_at"].startswith(date)]
            close = [p["equity"] for p in points if p["t"][:10] <= date][-1]
            days.append({
                "date": date,
                "pnl_usdt": round(sum(r["pnl_usdt"] for r in today), 2),
                "trades": len(today),
                "wins": sum(r["pnl_usdt"] > 0 for r in today),
                "losses": sum(r["pnl_usdt"] < 0 for r in today),
                "equity_close": close,
            })
        daily[book] = days
        summary_books[book] = {"start_equity": start, "equity": points[-1]["equity"], "trades": len(br)}
    # Publisher figures of the all book, typed in from KNOWN as the publisher would print them
    k = KNOWN["all"]
    summary_books["all"].update({
        "return_pct": k["return_pct"], "closed_today_usdt": k["closed_today_usdt"],
        "closed_today_pct": k["closed_today_pct"], "wins": 24, "losses": 16,
        "win_rate_pct": k["win_rate_pct"], "profit_factor": k["profit_factor"],
        "avg_win_usdt": k["avg_win_usdt"], "avg_loss_usdt": k["avg_loss_usdt"],
        "avg_pct_margin": k["avg_pct_margin"], "max_dd_pct": k["max_dd_pct"], "max_dd_usdt": k["max_dd_usdt"],
    })
    head = {"as_of": AS_OF, "synthetic": True, "note": "fixture, made-up numbers"}
    return {
        "summary": {**head, "live_since": LIVE_SINCE, "books": summary_books},
        "equity": {**head, "books": equity},
        "daily": {**head, "books": daily},
        "trades": {**head, "delay_minutes": DELAY_MINUTES, "rows": rows},
        "epochs": {**head, "rows": [
            {"name": "epoch 1", "start": "2026-11-01", "end": "2026-11-10"},
            {"name": "epoch 2", "start": "2026-11-11", "end": None},
        ]},
    }


def write(out_dir: Path = FIXTURE_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, doc in build().items():
        p = out_dir / f"{name}.json"
        with p.open("w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(doc, indent=2) + "\n")
        paths.append(p)
    return paths


def load(folder: Path = FIXTURE_DIR) -> dict[str, dict]:
    return {n: json.loads((folder / f"{n}.json").read_text(encoding="utf-8"))
            for n in ("summary", "equity", "daily", "trades", "epochs")}
