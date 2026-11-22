"""Proof of the pre-registered design on the Upworthy Research Archive (Matias, Munger, Le Quere and
Ebersole 2021, CC BY 4.0).

Steps, in the order of the spec:

a. Design checks on the exploratory split only.
b. Confirmatory split: every test with exactly two packages and at least 1,000 impressions per package
   is read out with the five-look procedure. The archive has no impression order, so each arm's
   impressions are put in a uniformly random order (fixed seed) and the clicks at each look follow the
   hypergeometric law of that order.
c. Calibration: null replicates made by permuting the package labels within a test, then the same
   random order. The false positive rate is the share that cross the boundary.
d. Power: binomial replicates at the design's sample size per arm, with the baseline rate taken from a
   confirmatory test and arm B at 1.2 times that rate. The archive's tests are much smaller than the
   design's sample, so the detection rate within each test's own impressions is reported as well.
e. Variance reduction: the pooled effect with and without blocking by test, and a CUPED-style adjustment
   whose covariate is the exploratory click rate of the same headlines. No test appears in both splits
   (checked), so headlines are matched instead.

Package A of a test is the package created first (ties broken by the archive's row number).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from . import boundary, power, sequential
from .download import ensure

SEED = 20261122
MIN_IMPRESSIONS = 1000
ATTRIBUTION = ("Derived from the Upworthy Research Archive (Matias, Munger, Le Quere and Ebersole 2021, "
               "Scientific Data 8, 195), CC BY 4.0, https://upworthy.natematias.com/")


def _packages(path: Path) -> pd.DataFrame:
    con = duckdb.connect()
    df = con.sql(f"""
        select column00 as row_id, clickability_test_id as test_id, created_at, headline,
               impressions, clicks
        from read_csv_auto('{path.as_posix()}')
    """).df()
    con.close()
    return df


def two_package_tests(df: pd.DataFrame, min_impressions: int = MIN_IMPRESSIONS) -> pd.DataFrame:
    """One row per test with exactly two packages and at least ``min_impressions`` each, A first created."""
    k = df.groupby("test_id")["row_id"].transform("size")
    two = df[k == 2].sort_values(["test_id", "created_at", "row_id"])
    ok = two.groupby("test_id")["impressions"].transform("min") >= min_impressions
    two = two[ok]
    a = two.groupby("test_id").nth(0).set_index("test_id")
    b = two.groupby("test_id").nth(1).set_index("test_id")
    out = pd.DataFrame({
        "n_a": a["impressions"].astype(np.int64), "c_a": a["clicks"].astype(np.int64),
        "n_b": b["impressions"].astype(np.int64), "c_b": b["clicks"].astype(np.int64),
        "headline_a": a["headline"], "headline_b": b["headline"],
    })
    return out.sort_index()


@dataclass
class Settings:
    sample_tests: int | None = None  # None means every eligible test
    calibration_reps: int = 2000
    power_reps: int = 2000
    seed: int = SEED


def _rngs(seed: int) -> dict[str, np.random.Generator]:
    names = ["sample", "readout", "calibration", "power", "power_archive", "crossfit"]
    kids = np.random.SeedSequence(seed).spawn(len(names))
    return {n: np.random.default_rng(s) for n, s in zip(names, kids)}


def _design_checks(expl: pd.DataFrame, b: np.ndarray) -> dict:
    t = two_package_tests(expl)
    rate = (t.c_a + t.c_b) / (t.n_a + t.n_b)
    first_look_clicks = np.minimum(t.c_a, t.c_b) / 5
    return {
        "split": "exploratory",
        "tests_two_packages_min_1000": int(len(t)),
        "median_impressions_per_package": float(np.median(np.r_[t.n_a, t.n_b])),
        "median_click_rate": round(float(np.median(rate)), 5),
        "share_tests_with_5_clicks_per_arm_at_look_1": round(float(np.mean(first_look_clicks >= 5)), 4),
        "share_significant_fixed_test": round(float(np.mean(np.abs(sequential.pooled_z(t.c_a, t.n_a, t.c_b, t.n_b)) >= 1.959964)), 4),
        "choice": ("Keep the pooled two-proportion Z at every look. The median click rate and impression count give "
                   "enough clicks per arm from look 2 onwards on most tests, and the first look's boundary is so high "
                   "that a small-count Z cannot cross it by chance alone."),
    }


def readout(tests: pd.DataFrame, b: np.ndarray, rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    n_a, c_a = sequential.hypergeometric_looks(rng, tests.n_a.values, tests.c_a.values)
    n_b, c_b = sequential.hypergeometric_looks(rng, tests.n_b.values, tests.c_b.values)
    r = sequential.run(c_a, n_a, c_b, n_b, b)
    per = pd.DataFrame({
        "test_id": tests.index, "n_a": tests.n_a.values, "c_a": tests.c_a.values,
        "n_b": tests.n_b.values, "c_b": tests.c_b.values,
        "stop_look": r["stop_look"], "decision": r["decision"], "z_at_stop": np.round(r["z_stop"], 4),
    })
    z_final = sequential.pooled_z(tests.c_a.values, tests.n_a.values, tests.c_b.values, tests.n_b.values)
    n = len(per)
    summary = {
        "tests_analysed": n,
        "stopped_early_pct": round(100 * float(np.mean(r["crossed"] & (r["stop_look"] < len(b)))), 1),
        "crossed_any_look_pct": round(100 * float(np.mean(r["crossed"])), 1),
        "decisions_for_b_pct": round(100 * float(np.mean(r["decision"] == "B")), 1),
        "decisions_for_a_pct": round(100 * float(np.mean(r["decision"] == "A")), 1),
        "no_decision_pct": round(100 * float(np.mean(r["decision"] == "none")), 1),
        "stop_look_counts": {str(k): int(np.sum(r["stop_look"] == k)) for k in range(1, len(b) + 1)},
        "fixed_test_significant_pct": round(100 * float(np.mean(np.abs(z_final) >= 1.959964)), 1),
        "median_impressions_per_package": float(np.median(np.r_[tests.n_a, tests.n_b])),
    }
    return per, summary


def _wilson(k: int, n: int) -> list[float]:
    z = 1.959964
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(centre - half, 4), round(centre + half, 4)]


def calibration(tests: pd.DataFrame, b: np.ndarray, reps: int, rng: np.random.Generator) -> dict:
    idx = rng.integers(0, len(tests), reps)
    t = tests.iloc[idx]
    n_tot = (t.n_a + t.n_b).values
    c_tot = (t.c_a + t.c_b).values
    c_a = rng.hypergeometric(c_tot, n_tot - c_tot, t.n_a.values)  # labels permuted within the test
    c_b = c_tot - c_a
    na, ca = sequential.hypergeometric_looks(rng, t.n_a.values, c_a)
    nb, cb = sequential.hypergeometric_looks(rng, t.n_b.values, c_b)
    r = sequential.run(ca, na, cb, nb, b)
    z = r["z"]
    k = int(r["crossed"].sum())
    naive = int((np.abs(z) >= 1.959964).any(axis=1).sum())
    fixed = int((np.abs(z[:, -1]) >= 1.959964).sum())
    return {
        "replicates": reps,
        "method": "package labels permuted within a randomly drawn confirmatory test, impressions in random order",
        "false_positive_rate": round(k / reps, 4),
        "false_positive_ci95": _wilson(k, reps),
        "fixed_test_false_positive_rate": round(fixed / reps, 4),
        "naive_peeking_false_positive_rate": round(naive / reps, 4),
        "nominal_alpha": 0.05,
    }


def power_check(tests: pd.DataFrame, b: np.ndarray, reps: int, rng: np.random.Generator,
                rng_archive: np.random.Generator) -> dict:
    t = np.arange(1, len(b) + 1) / len(b)
    infl = boundary.inflation_factor(t, b)
    idx = rng.integers(0, len(tests), reps)
    tt = tests.iloc[idx]
    p0 = ((tt.c_a + tt.c_b) / (tt.n_a + tt.n_b)).values
    p1 = p0 * (1 + power.MDE_RELATIVE)
    n_plan = np.array([math.ceil(power.n_fixed_per_arm(p) * infl) for p in p0], dtype=np.int64)
    na, ca = sequential.binomial_looks(rng, n_plan, p0)
    nb, cb = sequential.binomial_looks(rng, n_plan, p1)
    r = sequential.run(ca, na, cb, nb, b)
    detect = r["crossed"] & (r["decision"] == "B")
    k = int(detect.sum())
    # Same effect, but only the test's own impressions
    na2, ca2 = sequential.binomial_looks(rng_archive, tt.n_a.values, p0)
    nb2, cb2 = sequential.binomial_looks(rng_archive, tt.n_b.values, p1)
    r2 = sequential.run(ca2, na2, cb2, nb2, b)
    k2 = int((r2["crossed"] & (r2["decision"] == "B")).sum())
    stop_t = t[r["stop_look"] - 1]
    return {
        "replicates": reps,
        "method": ("binomial replicates at the design's n per arm for the baseline rate of a randomly drawn confirmatory "
                   "test, arm B at 1.2 times that rate"),
        "mde_relative": power.MDE_RELATIVE,
        "detection_rate": round(k / reps, 4),
        "detection_ci95": _wilson(k, reps),
        "target_power": power.POWER,
        "median_n_per_arm_planned": int(np.median(n_plan)),
        "mean_information_at_stop": round(float(np.mean(stop_t)), 4),
        "detection_rate_at_archive_n": round(k2 / reps, 4),
        "median_n_per_arm_archive": int(np.median(np.r_[tt.n_a.values, tt.n_b.values])),
    }


def _headline_rates(expl: pd.DataFrame) -> pd.Series:
    g = expl.groupby("headline")[["clicks", "impressions"]].sum()
    g = g[g.impressions >= MIN_IMPRESSIONS]
    return g.clicks / g.impressions


def variance_reduction(tests: pd.DataFrame, expl: pd.DataFrame, rng: np.random.Generator) -> dict:
    pa = tests.c_a / tests.n_a
    pb = tests.c_b / tests.n_b
    # Unblocked: every impression pooled as if the whole archive were one completely randomised test
    na_t, nb_t = tests.n_a.sum(), tests.n_b.sum()
    pa_all, pb_all = tests.c_a.sum() / na_t, tests.c_b.sum() / nb_t
    var_unblocked = pa_all * (1 - pa_all) / na_t + pb_all * (1 - pb_all) / nb_t
    # Blocked by test, weights proportional to the test's impressions
    w = (tests.n_a + tests.n_b) / (tests.n_a + tests.n_b).sum()
    var_i = pa * (1 - pa) / tests.n_a + pb * (1 - pb) / tests.n_b
    est_blocked = float((w * (pb - pa)).sum())
    var_blocked = float((w**2 * var_i).sum())

    # CUPED-style adjustment with the exploratory click rate of the same headlines
    rates = _headline_rates(expl)
    xa = tests.headline_a.map(rates)
    xb = tests.headline_b.map(rates)
    m = xa.notna() & xb.notna()
    y = (pb - pa)[m].values
    x = (xb - xa)[m].values
    n_m = int(m.sum())
    out_cuped: dict = {"matched_tests": n_m}
    if n_m >= 10:
        theta_in = float(np.cov(x, y, ddof=1)[0, 1] / np.var(x, ddof=1))
        rho = float(np.corrcoef(x, y)[0, 1])
        fold = rng.permutation(n_m) % 2
        y_adj = np.empty(n_m)
        thetas = []
        for f in (0, 1):
            tr, te = fold != f, fold == f
            th = float(np.cov(x[tr], y[tr], ddof=1)[0, 1] / np.var(x[tr], ddof=1))
            thetas.append(round(th, 4))
            y_adj[te] = y[te] - th * (x[te] - x[tr].mean())
        red = 1 - float(np.var(y_adj, ddof=1) / np.var(y, ddof=1))
        out_cuped.update({
            "covariate": "exploratory click rate of headline B minus headline A (headlines with 1,000 impressions or more)",
            "outcome": "confirmatory click-rate difference B minus A per test",
            "correlation": round(rho, 4),
            "theta_in_sample": round(theta_in, 4),
            "theta_cross_fitted": thetas,
            "variance_reduction_in_sample_pct": round(100 * rho**2, 2),
            "variance_reduction_cross_fitted_pct": round(100 * red, 2),
        })
    return {
        "tests": int(len(tests)),
        "unblocked_estimate_pp": round(100 * float(pb_all - pa_all), 4),
        "blocked_estimate_pp": round(100 * est_blocked, 4),
        "unblocked_variance": float(var_unblocked),
        "blocked_variance": var_blocked,
        "blocked_variance_ratio": round(var_blocked / float(var_unblocked), 4),
        "cuped": out_cuped,
    }


def run_all(settings: Settings) -> dict[str, dict]:
    rng = _rngs(settings.seed)
    expl = _packages(ensure("exploratory"))
    conf = _packages(ensure("confirmatory"))
    tests = two_package_tests(conf)
    eligible = len(tests)
    if settings.sample_tests and settings.sample_tests < eligible:
        pick = np.sort(rng["sample"].choice(eligible, settings.sample_tests, replace=False))
        tests = tests.iloc[pick]
    b = boundary.lan_demets_obf(5, 0.05)
    per, summary = readout(tests, b, rng["readout"])
    common = {"licence": ATTRIBUTION, "seed": settings.seed, "boundary": [round(float(x), 4) for x in b]}
    read = {
        **common,
        "eligible_confirmatory_tests": eligible,
        "order_note": ("The archive has no impression order. Each arm's impressions are put in a uniformly random order "
                       "with a fixed seed, so the stop look depends on that order."),
        "package_a_rule": "package created first, ties broken by the archive row number",
        "design_from_exploratory": _design_checks(expl, b),
        "summary": summary,
        "tests": per.to_dict(orient="records"),
    }
    return {
        "upworthy_readout": read,
        "calibration": {**common, **calibration(tests, b, settings.calibration_reps, rng["calibration"])},
        "power": {**common, **power_check(tests, b, settings.power_reps, rng["power"], rng["power_archive"])},
        "variance_reduction": {**common, **variance_reduction(tests, expl, rng["crossfit"])},
    }
