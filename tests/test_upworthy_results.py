"""Archive proof (acceptance criteria 5 to 8), read from results/, plus unit checks of the procedure."""
import json

import numpy as np
import pandas as pd
import pytest

from tickmark_analytics import boundary, sequential, upworthy


def _r(repo_root, name):
    return json.loads((repo_root / "results" / f"{name}.json").read_text(encoding="utf-8"))


def test_calibration_at_most_0_06_on_2000_replicates(repo_root):
    c = _r(repo_root, "calibration")
    assert c["replicates"] == 2000
    assert c["false_positive_rate"] <= 0.06
    assert c["naive_peeking_false_positive_rate"] > c["false_positive_rate"]


def test_power_at_least_0_75_on_2000_replicates(repo_root):
    p = _r(repo_root, "power")
    assert p["replicates"] == 2000 and p["mde_relative"] == 0.2
    assert p["detection_rate"] >= 0.75


def test_variance_reduction_reported(repo_root):
    v = _r(repo_root, "variance_reduction")
    assert v["blocked_variance_ratio"] < 1.0
    assert isinstance(v["cuped"]["variance_reduction_cross_fitted_pct"], float)


def test_readout_at_least_500_tests_each_with_stop_and_decision(repo_root):
    r = _r(repo_root, "upworthy_readout")
    assert r["summary"]["tests_analysed"] >= 500 and len(r["tests"]) == r["summary"]["tests_analysed"]
    for t in r["tests"]:
        assert 1 <= t["stop_look"] <= 5 and t["decision"] in ("A", "B", "none")
        assert min(t["n_a"], t["n_b"]) >= 1000
    assert sum(r["summary"]["stop_look_counts"].values()) == r["summary"]["tests_analysed"]
    assert "CC BY 4.0" in r["licence"]


def test_smoke_sample_sizes(repo_root):
    r = json.loads((repo_root / "results" / "smoke" / "upworthy_readout.json").read_text(encoding="utf-8"))
    c = json.loads((repo_root / "results" / "smoke" / "calibration.json").read_text(encoding="utf-8"))
    assert r["summary"]["tests_analysed"] == 200 and c["replicates"] == 200


def test_two_package_filter_and_a_is_created_first():
    df = pd.DataFrame({
        "row_id": [1, 2, 3, 4, 5, 6, 7],
        "test_id": ["t1", "t1", "t2", "t2", "t2", "t3", "t3"],
        "created_at": pd.to_datetime(["2020-01-02", "2020-01-01", "2020-01-01", "2020-01-01", "2020-01-01",
                                      "2020-01-01", "2020-01-01"]),
        "headline": list("abcdefg"),
        "impressions": [1500, 1200, 2000, 2000, 2000, 999, 5000],
        "clicks": [10, 20, 1, 1, 1, 5, 5],
    })
    t = upworthy.two_package_tests(df)
    assert list(t.index) == ["t1"]
    assert t.loc["t1", "n_a"] == 1200 and t.loc["t1", "headline_a"] == "b"


def test_hypergeometric_looks_end_at_the_totals():
    rng = np.random.default_rng(0)
    n, c = np.array([1000, 2501]), np.array([17, 40])
    m, k = sequential.hypergeometric_looks(rng, n, c)
    assert (m[:, -1] == n).all() and (k[:, -1] == c).all()
    assert (np.diff(k, axis=1) >= 0).all() and (np.diff(m, axis=1) > 0).all()


def test_procedure_stops_at_first_crossing():
    b = boundary.lan_demets_obf(5)
    n = np.vstack([np.arange(1, 6) * 10000] * 2)
    c_a = n * 0.10
    c_b = np.vstack([n[0] * 0.20, n[1] * 0.10])
    r = sequential.run(c_a, n, c_b, n, b)
    assert r["stop_look"].tolist() == [1, 5]
    assert r["decision"].tolist() == ["B", "none"]


@pytest.mark.parametrize("seed", [1, 2])
def test_null_calibration_on_synthetic_tests_is_near_alpha(seed):
    tests = pd.DataFrame({"n_a": [20000] * 50, "c_a": [300] * 50, "n_b": [20000] * 50, "c_b": [300] * 50})
    out = upworthy.calibration(tests, boundary.lan_demets_obf(5), 3000, np.random.default_rng(seed))
    assert 0.03 < out["false_positive_rate"] < 0.07
