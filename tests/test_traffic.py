"""Traffic statement (acceptance criterion 11): a measured figure with its date range, or the exact string
"no analytics yet". The API is mocked here, so the tests never call Cloudflare."""
import datetime as dt
import json

import httpx

from tickmark_analytics import traffic

TODAY = dt.date(2026, 11, 22)


def _transport(daily, paths=None, perf=None):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.headers["Authorization"] == "Bearer test-token-not-real"
        q = body["query"]
        if "Daily" in q:
            data = {"rumPageloadEventsAdaptiveGroups": daily}
        elif "Paths" in q:
            data = {"rumPageloadEventsAdaptiveGroups": paths or []}
        else:
            data = {"rumPerformanceEventsAdaptiveGroups": perf or []}
        return httpx.Response(200, json={"data": {"viewer": {"accounts": [data]}}, "errors": None})
    return httpx.MockTransport(handler)


def _day(date, count, visits, host="example.invalid"):
    return {"count": count, "sum": {"visits": visits}, "dimensions": {"date": date, "requestHost": host}}


def test_no_token_gives_the_exact_string():
    r = traffic.measure(None, None, TODAY)
    assert r["status"] == "no analytics yet"
    assert r["statement"] == "no analytics yet, beacon patch pending"
    assert r["api_queried"] is False and "visits_per_day" not in r


def test_zero_visits_is_no_analytics_yet():
    r = traffic.measure("test-token-not-real", "acct", TODAY, _transport([]))
    assert r["status"] == "no analytics yet" and r["visits_total"] == 0
    assert r["date_range"] == ["2026-11-08", "2026-11-21"]


def test_measured_traffic_and_days_to_sample():
    days = [_day(f"2026-11-{d:02d}", 120, 100) for d in range(8, 22)]
    paths = [{"count": 700, "dimensions": {"requestPath": "/"}}, {"count": 140, "dimensions": {"requestPath": "/trades"}}]
    perf = [{"count": 50, "quantiles": {"pageLoadTimeP75": 850000}}]
    r = traffic.measure("test-token-not-real", "acct", TODAY, _transport(days, paths, perf))
    assert r["status"] == "measured" and r["visits_per_day"] == 100.0
    assert r["baseline_p0_measured"] == 0.1 and r["baseline_p0_used"] == 0.1
    assert r["page_load_p75_ms"] == 850.0
    assert r["days_to_sample_size"] == round(2 * r["n_per_arm"] / 100, 1)
    assert r["feasible_within_90_days"] is True


def test_short_data_uses_the_planning_baseline_and_says_not_feasible():
    r = traffic.measure("test-token-not-real", "acct", TODAY, _transport([_day("2026-11-20", 10, 10)]))
    assert r["baseline_p0_used"] == 0.1 and "not measured" in r["baseline_note"]
    assert r["feasible_within_90_days"] is False and "not feasible at current traffic" in r["statement"]


def test_committed_traffic_file_is_measured_or_no_analytics(repo_root):
    r = json.loads((repo_root / "results" / "traffic.json").read_text(encoding="utf-8"))
    if r["status"] == "measured":
        assert isinstance(r["visits_per_day"], (int, float)) and len(r["date_range"]) == 2
        assert r["api_queried"] is True and r["visits_total"] > 0
    else:
        assert "no analytics yet" in r["statement"]
