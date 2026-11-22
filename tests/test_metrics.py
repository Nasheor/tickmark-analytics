"""Metric tree (acceptance criterion 9): every yaml metric is implemented, every implemented metric is in the
yaml, and the fixture figures equal the hand-worked answers to 2 decimals."""
import copy
import datetime as dt
import json

import pytest

from tickmark_analytics import fixtures, metrics

NOW = dt.datetime.fromisoformat(fixtures.NOW.replace("Z", "+00:00"))
FIELDS = {"name", "role", "formula", "source_document", "source_key", "direction", "guardrail_limit"}


@pytest.fixture(scope="module")
def docs():
    return fixtures.load()


def _values(docs, book="all", period=metrics.SINCE_LIVE, traffic=None):
    return {r["name"]: r["value"] for r in metrics.evaluate(docs, book, period, NOW, traffic)}


def test_yaml_and_registry_agree():
    missing, extra = metrics.check_registry()
    assert not missing, f"in metrics.yaml without a formula: {missing}"
    assert not extra, f"formula without a metrics.yaml entry: {extra}"


def test_every_metric_has_the_six_fields():
    defs = metrics.load_definitions()
    for m in defs["metrics"]:
        assert FIELDS <= set(m), m["name"]
        assert m["direction"] in ("up", "down")
    assert defs["north_star"]["name"] == "return_pct" and defs["north_star"]["book"] == "all"


def test_committed_fixtures_equal_the_generator(repo_root):
    built = fixtures.build()
    for name, doc in built.items():
        on_disk = json.loads((fixtures.FIXTURE_DIR / f"{name}.json").read_text(encoding="utf-8"))
        assert on_disk == doc, name


@pytest.mark.parametrize("key", list(fixtures.KNOWN))
def test_fixture_known_answers_zero_mismatches(docs, key):
    book, _, period = key.partition("/")
    got = _values(docs, book, period or metrics.SINCE_LIVE)
    bad = {k: (got[k], v) for k, v in fixtures.KNOWN[key].items() if round(got[k], 2) != round(v, 2)}
    assert not bad, bad


def test_computed_figures_match_the_publisher_figures(docs):
    rows = metrics.evaluate(docs, "all", metrics.SINCE_LIVE, NOW)
    checked = [r for r in rows if r["publisher_value"] is not None]
    assert len(checked) == 11
    assert all(r["matches_publisher"] for r in checked), [r["name"] for r in checked if not r["matches_publisher"]]


def test_guardrails_breach_when_they_should(docs):
    d = copy.deepcopy(docs)
    d["trades"]["rows"] = d["trades"]["rows"][3:]  # three listed rows lost
    late = dt.datetime(2026, 11, 20, 14, 0, tzinfo=dt.timezone.utc)
    rows = {r["name"]: r for r in metrics.evaluate(d, "all", metrics.SINCE_LIVE, late)}
    assert rows["listing_completeness_pct"]["value"] == 92.5
    assert rows["listing_completeness_pct"]["status"] == "breach"
    assert rows["freshness_minutes"]["value"] == 60.0
    assert rows["freshness_minutes"]["status"] == "breach"


def test_delay_window_is_netted_out(docs):
    d = copy.deepcopy(docs)
    d["summary"]["as_of"] = "2026-11-20T12:00:00Z"  # trade T040 at 11:30 now falls inside the 60 minute delay
    d["trades"]["rows"] = d["trades"]["rows"][:-1]
    assert _values(d)["listing_completeness_pct"] == 100.0


def test_site_health_from_traffic_only_when_measured(docs):
    assert _values(docs)["visits_per_day"] is None
    t = {"status": "measured", "visits_per_day": 12.5, "page_load_p75_ms": 900.0}
    v = _values(docs, traffic=t)
    assert v["visits_per_day"] == 12.5 and v["page_load_p75_ms"] == 900.0
    assert _values(docs, traffic={"status": "no analytics yet", "visits_per_day": 0})["visits_per_day"] is None
