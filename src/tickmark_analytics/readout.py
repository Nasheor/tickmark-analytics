"""The read-out the live test will produce, filled here from a synthetic fixture.

Cloudflare Web Analytics reports counts per path, day, device type and country, so the fixture is a
table of visits and trades-view conversions per arm and stratum at each look. CUPED follows the
pre-registration: the covariate is the stratum's mean page load time in the 14 days before the start,
and θ is estimated from both arms together at the visit level. Because the covariate is constant within a
stratum, the variance reduction is at most the share of conversion variance that lies between strata.

``python -m tickmark_analytics readout --fixture`` writes ``results/readout_fixture.json`` and
``experiments/readout_fixture.md``. Both are labelled "fixture, not a live result".
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import jinja2
import numpy as np

from . import power, sequential

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "experiments" / "readout_template.md"
MEMO = ROOT / "experiments" / "readout_fixture.md"
OUT = ROOT / "results" / "readout_fixture.json"
LABEL = "fixture, not a live result"
SEED = 7

STRATA = [  # device, country, share of visits, conversion rate in arm A, pre-period page load ms
    ("desktop", "IE", 0.22, 0.135, 820.0),
    ("desktop", "GB", 0.14, 0.120, 880.0),
    ("desktop", "other", 0.12, 0.105, 1010.0),
    ("mobile", "IE", 0.24, 0.090, 1350.0),
    ("mobile", "GB", 0.14, 0.080, 1480.0),
    ("mobile", "other", 0.14, 0.070, 1720.0),
]
TRUE_RELATIVE_EFFECT = 0.20
GUARDRAILS_FIXTURE = {  # made-up guardrail readings at every look
    "page_load_p75_ms": {"A": 1240.0, "B": 1275.0},
    "bounce_proxy_pct": {"A": 41.0, "B": 42.5},
    "freshness_minutes_max": 9.0,
}


def simulate(seed: int = SEED) -> dict:
    """Cumulative visits and conversions per arm, stratum and look for a design at p0 0.10."""
    rng = np.random.default_rng(seed)
    d = power.design(power.P0_PLANNING)
    shares = np.array([s[2] for s in STRATA])
    p_a = np.array([s[3] for s in STRATA])
    p_b = p_a * (1 + TRUE_RELATIVE_EFFECT)
    looks = []
    cum = {arm: {"n": np.zeros(len(STRATA), dtype=int), "c": np.zeros(len(STRATA), dtype=int)} for arm in "AB"}
    prev = 0
    for size in d.look_sizes_per_arm:
        step = size - prev
        prev = size
        for arm, p in (("A", p_a), ("B", p_b)):
            n = rng.multinomial(step, shares)
            cum[arm]["n"] = cum[arm]["n"] + n
            cum[arm]["c"] = cum[arm]["c"] + rng.binomial(n, p)
        looks.append({arm: {"visits": cum[arm]["n"].tolist(), "conversions": cum[arm]["c"].tolist()} for arm in "AB"})
    return {
        "label": LABEL, "seed": seed, "design": d.to_dict(),
        "strata": [{"device": s[0], "country": s[1], "pre_period_page_load_ms": s[4]} for s in STRATA],
        "true_relative_effect": TRUE_RELATIVE_EFFECT, "looks": looks, "guardrails": GUARDRAILS_FIXTURE,
    }


def cuped(look: dict, x: np.ndarray) -> dict:
    """Unadjusted and CUPED-adjusted difference B − A with their standard errors at one look."""
    na, ca = np.array(look["A"]["visits"]), np.array(look["A"]["conversions"])
    nb, cb = np.array(look["B"]["visits"]), np.array(look["B"]["conversions"])
    n_s, c_s = na + nb, ca + cb
    N = n_s.sum()
    y_s = c_s / n_s
    ybar = c_s.sum() / N
    xbar = float((n_s * x).sum() / N)
    var_x = float((n_s * (x - xbar) ** 2).sum() / N)
    cov_xy = float((n_s * (y_s - ybar) * (x - xbar)).sum() / N)
    var_y = ybar * (1 - ybar)
    theta = cov_xy / var_x if var_x > 0 else 0.0
    pa, pb = ca.sum() / na.sum(), cb.sum() / nb.sum()
    xa, xb = float((na * x).sum() / na.sum()), float((nb * x).sum() / nb.sum())
    d = pb - pa
    se = math.sqrt(pa * (1 - pa) / na.sum() + pb * (1 - pb) / nb.sum())
    d_adj = d - theta * (xb - xa)
    v_adj = max(var_y - 2 * theta * cov_xy + theta**2 * var_x, 1e-12)
    se_adj = math.sqrt(v_adj * (1 / na.sum() + 1 / nb.sum()))
    se_unadj_pooledvar = math.sqrt(var_y * (1 / na.sum() + 1 / nb.sum()))
    return {
        "visits_a": int(na.sum()), "visits_b": int(nb.sum()),
        "rate_a": pa, "rate_b": pb, "diff": d, "se": se, "z": float(sequential.pooled_z(ca.sum(), na.sum(), cb.sum(), nb.sum())),
        "theta": theta, "diff_cuped": d_adj, "se_cuped": se_adj, "z_cuped": d_adj / se_adj,
        "variance_reduction_pct": 100 * (1 - (se_adj / se_unadj_pooledvar) ** 2),
    }


def analyse(data: dict) -> dict:
    d = data["design"]
    b = np.array(d["boundary"])
    x = np.array([s["pre_period_page_load_ms"] for s in data["strata"]])
    rows = [cuped(lk, x) for lk in data["looks"]]
    g = data["guardrails"]
    load_breach = g["page_load_p75_ms"]["B"] > 1.10 * g["page_load_p75_ms"]["A"]
    bounce_breach = g["bounce_proxy_pct"]["B"] - g["bounce_proxy_pct"]["A"] > 5.0
    fresh_breach = g["freshness_minutes_max"] > 30
    stop, reason = len(rows), "look 5 reached without crossing"
    for k, r in enumerate(rows):
        if load_breach or bounce_breach:
            stop, reason = k + 1, "guardrail breach"
            break
        if abs(r["z_cuped"]) >= b[k]:
            stop, reason = k + 1, "efficacy boundary crossed"
            break
    r = rows[stop - 1]
    bk = float(b[stop - 1])
    lo, hi = r["diff_cuped"] - bk * r["se_cuped"], r["diff_cuped"] + bk * r["se_cuped"]
    if reason == "efficacy boundary crossed" and r["z_cuped"] > 0 and not (load_breach or bounce_breach):
        decision = "ship B"
    else:
        decision = "keep A"

    def pp(v: float) -> float:
        return round(100 * v, 2)

    return {
        "label": LABEL,
        "stop_look": stop, "stop_reason": reason, "boundary_at_stop": round(bk, 4),
        "visits_a": r["visits_a"], "visits_b": r["visits_b"],
        "rate_a_pct": pp(r["rate_a"]), "rate_b_pct": pp(r["rate_b"]),
        "effect_pp": pp(r["diff_cuped"]), "effect_relative_pct": round(100 * r["diff_cuped"] / r["rate_a"], 1),
        "rci95_pp": [pp(lo), pp(hi)],
        "effect_unadjusted_pp": pp(r["diff"]), "z_unadjusted": round(r["z"], 3), "z_cuped": round(r["z_cuped"], 3),
        "cuped_variance_reduction_pct": round(r["variance_reduction_pct"], 2),
        "guardrails": {
            "page_load_p75": {"A": g["page_load_p75_ms"]["A"], "B": g["page_load_p75_ms"]["B"], "limit": "B at most 10 % above A",
                              "status": "breach" if load_breach else "ok"},
            "bounce_proxy": {"A": g["bounce_proxy_pct"]["A"], "B": g["bounce_proxy_pct"]["B"], "limit": "B at most 5 points above A",
                             "status": "breach" if bounce_breach else "ok"},
            "record_freshness": {"max_minutes": g["freshness_minutes_max"], "limit": "at most 30 minutes",
                                 "status": "breach" if fresh_breach else "ok"},
        },
        "decision": decision,
        "looks": [{"look": i + 1, "visits_per_arm": rr["visits_a"], "z_cuped": round(rr["z_cuped"], 3),
                   "boundary": round(float(b[i]), 4)} for i, rr in enumerate(rows[:stop])],
        "design": {k: d[k] for k in ("p0", "mde_relative", "alpha", "power", "looks", "n_per_arm", "boundary")},
        "seed": data["seed"], "true_relative_effect": data["true_relative_effect"],
    }


def run(out: Path = OUT, memo: Path = MEMO) -> dict:
    res = analyse(simulate())
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(res, indent=2) + "\n")
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATE.parent)), undefined=jinja2.StrictUndefined,
                             keep_trailing_newline=True)
    text = env.get_template(TEMPLATE.name).render(r=res)
    with memo.open("w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return res
