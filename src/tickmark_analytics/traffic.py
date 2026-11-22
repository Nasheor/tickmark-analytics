"""Traffic statement from the Cloudflare GraphQL Analytics API (read-only).

``python -m tickmark_analytics traffic`` reads the last 14 complete days of Web Analytics page loads and
visits for the account in ``CF_ACCOUNT_ID`` with the read-only ``CF_ANALYTICS_TOKEN`` from ``../.env``.
It writes ``results/traffic.json``. With no token, or when the API returns no visits, the statement is
"no analytics yet, beacon patch pending". A visit count is never estimated or filled in by hand. The token
and the account id are never written to any file or printed.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

from . import power

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results" / "traffic.json"
API = "https://api.cloudflare.com/client/v4/graphql"
WINDOW_DAYS = 14
NO_ANALYTICS = "no analytics yet"
DEFERRAL_DAYS = 90

QUERY_DAILY = """
query Daily($account: string!, $start: Date!, $end: Date!) {
  viewer {
    accounts(filter: {accountTag: $account}) {
      rumPageloadEventsAdaptiveGroups(limit: 100, filter: {date_geq: $start, date_leq: $end}, orderBy: [date_ASC]) {
        count
        sum { visits }
        dimensions { date requestHost }
      }
    }
  }
}
"""

QUERY_PATHS = """
query Paths($account: string!, $start: Date!, $end: Date!) {
  viewer {
    accounts(filter: {accountTag: $account}) {
      rumPageloadEventsAdaptiveGroups(limit: 1000, filter: {date_geq: $start, date_leq: $end}) {
        count
        dimensions { requestPath }
      }
    }
  }
}
"""

QUERY_P75 = """
query Perf($account: string!, $start: Date!, $end: Date!) {
  viewer {
    accounts(filter: {accountTag: $account}) {
      rumPerformanceEventsAdaptiveGroups(limit: 1, filter: {date_geq: $start, date_leq: $end}) {
        count
        quantiles { pageLoadTimeP75 }
      }
    }
  }
}
"""


def window(today: dt.date | None = None) -> tuple[str, str]:
    today = today or dt.datetime.now(dt.timezone.utc).date()
    end = today - dt.timedelta(days=1)
    start = end - dt.timedelta(days=WINDOW_DAYS - 1)
    return start.isoformat(), end.isoformat()


def _post(client: httpx.Client, query: str, variables: dict) -> dict:
    r = client.post(API, json={"query": query, "variables": variables}, timeout=60)
    r.raise_for_status()
    body = r.json()
    if body.get("errors"):
        raise RuntimeError("GraphQL error: " + "; ".join(e.get("message", "") for e in body["errors"])[:300])
    return body["data"]["viewer"]["accounts"][0]


def _no_token(start: str, end: str) -> dict:
    return {"status": NO_ANALYTICS, "statement": f"{NO_ANALYTICS}, beacon patch pending",
            "api_queried": False, "date_range": [start, end]}


def measure(token: str | None, account: str | None, today: dt.date | None = None,
            transport: httpx.BaseTransport | None = None) -> dict:
    start, end = window(today)
    if not token or not account:
        return _no_token(start, end)
    var = {"account": account, "start": start, "end": end}
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    with httpx.Client(headers=headers, transport=transport) as c:
        daily = _post(c, QUERY_DAILY, var)["rumPageloadEventsAdaptiveGroups"]
        page_loads = int(sum(g["count"] for g in daily))
        visits = int(sum(g["sum"]["visits"] for g in daily))
        days_with_data = len({g["dimensions"]["date"] for g in daily})
        hosts = sorted({g["dimensions"]["requestHost"] for g in daily})
        out = {
            "api_queried": True,
            "source": "Cloudflare GraphQL Analytics API, rumPageloadEventsAdaptiveGroups, account scope",
            "date_range": [start, end],
            "window_days": WINDOW_DAYS,
            "page_loads_total": page_loads,
            "visits_total": visits,
            "days_with_data": days_with_data,
            "dates_with_data": sorted({g["dimensions"]["date"] for g in daily}),
            "hosts": hosts,
            "visits_per_day": round(visits / WINDOW_DAYS, 2),
        }
        if visits == 0:
            out.update({"status": NO_ANALYTICS,
                        "statement": (f"{NO_ANALYTICS}, beacon patch pending. The API returned {page_loads} page loads "
                                      f"and {visits} visits for {start} to {end}.")})
            return out
        paths = _post(c, QUERY_PATHS, var)["rumPageloadEventsAdaptiveGroups"]
        trades_views = int(sum(g["count"] for g in paths if g["dimensions"]["requestPath"].rstrip("/") == "/trades"))
        try:
            perf = _post(c, QUERY_P75, var)["rumPerformanceEventsAdaptiveGroups"]
            p75 = perf[0]["quantiles"]["pageLoadTimeP75"] if perf else None
        except (RuntimeError, httpx.HTTPError, KeyError, IndexError):
            p75 = None
    p0 = trades_views / visits
    use_p0 = p0 if (days_with_data >= WINDOW_DAYS and 0 < p0 < 1) else power.P0_PLANNING
    d = power.design(use_p0)
    days = power.days_to_sample(d.n_per_arm, out["visits_per_day"])
    out.update({
        "status": "measured",
        "trades_views_total": trades_views,
        "baseline_p0_measured": round(p0, 4),
        "baseline_p0_used": round(use_p0, 4),
        "page_load_p75_ms": None if p75 is None else round(p75 / 1000, 1),  # the API reports microseconds
        "n_per_arm": d.n_per_arm,
        "days_to_sample_size": None if days is None else round(days, 1),
        "feasible_within_90_days": days is not None and days <= DEFERRAL_DAYS,
        "baseline_note": ("measured over the full window" if use_p0 == p0 else
                          f"not measured (beacon data on {days_with_data} of {WINDOW_DAYS} days, {trades_views} trades views), "
                          f"planning value {power.P0_PLANNING} used"),
        "statement": (f"{out['visits_per_day']} visits per day measured over {start} to {end} ({visits} visits, "
                      f"beacon data on {days_with_data} of {WINDOW_DAYS} days). "
                      + (f"{round(days, 1)} days to reach {d.n_per_arm} visits per arm."
                         if days is not None and days <= DEFERRAL_DAYS else
                         f"{round(days, 1)} days to reach {d.n_per_arm} visits per arm, not feasible at current traffic.")),
    })
    return out


def run(out_path: Path = OUT) -> dict:
    load_dotenv(ROOT.parent / ".env", override=False)
    res = measure(os.environ.get("CF_ANALYTICS_TOKEN"), os.environ.get("CF_ACCOUNT_ID"))
    res["checked_on"] = dt.datetime.now(dt.timezone.utc).date().isoformat()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(res, indent=2) + "\n")
    return res
