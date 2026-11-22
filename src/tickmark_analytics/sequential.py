"""The pre-registered five-look procedure on cumulative counts, vectorised over many tests.

Inputs are arrays of shape (tests, looks) with cumulative impressions (or visits) and clicks (or
conversions) per arm. The statistic at each look is the pooled two-proportion Z. A test stops at the
first look where |Z| reaches the boundary.
"""
from __future__ import annotations

import numpy as np


def pooled_z(c_a: np.ndarray, n_a: np.ndarray, c_b: np.ndarray, n_b: np.ndarray) -> np.ndarray:
    """Z = (rate B − rate A) ÷ pooled standard error. Zero where the pooled rate is 0 or 1."""
    c_a, n_a, c_b, n_b = (np.asarray(x, dtype=float) for x in (c_a, n_a, c_b, n_b))
    p = (c_a + c_b) / (n_a + n_b)
    se = np.sqrt(p * (1 - p) * (1 / n_a + 1 / n_b))
    diff = c_b / n_b - c_a / n_a
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(se > 0, diff / se, 0.0)
    return z


def run(c_a: np.ndarray, n_a: np.ndarray, c_b: np.ndarray, n_b: np.ndarray, b: np.ndarray) -> dict[str, np.ndarray]:
    """Stop look (1 to K), whether the boundary was crossed, the decision and Z at the stop.

    Decision is "B" (crossed with B better), "A" (crossed with A better) or "none" (look K reached).
    """
    z = pooled_z(c_a, n_a, c_b, n_b)
    if z.ndim == 1:
        z = z[None, :]
    k_looks = z.shape[1]
    hit = np.abs(z) >= np.asarray(b)[None, :]
    crossed = hit.any(axis=1)
    first = np.where(crossed, hit.argmax(axis=1), k_looks - 1)
    z_stop = z[np.arange(len(z)), first]
    decision = np.where(crossed, np.where(z_stop > 0, "B", "A"), "none")
    return {"z": z, "stop_look": first + 1, "crossed": crossed, "decision": decision, "z_stop": z_stop}


def hypergeometric_looks(rng: np.random.Generator, n: np.ndarray, c: np.ndarray, k_looks: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Cumulative impressions and clicks at equally spaced looks when the n impressions of an arm,
    c of them clicked, arrive in a uniformly random order. Returns two (tests, looks) arrays."""
    n = np.asarray(n, dtype=np.int64)
    c = np.asarray(c, dtype=np.int64)
    m = np.stack([np.round(n * (k + 1) / k_looks).astype(np.int64) for k in range(k_looks)], axis=1)
    m[:, -1] = n
    clicks = np.zeros_like(m)
    got = np.zeros_like(n)
    seen = np.zeros_like(n)
    for k in range(k_looks):
        draw = m[:, k] - seen
        good = c - got
        bad = (n - seen) - good
        inc = rng.hypergeometric(good, bad, draw)
        got = got + inc
        seen = m[:, k]
        clicks[:, k] = got
    return m, clicks


def binomial_looks(rng: np.random.Generator, n: np.ndarray, p: np.ndarray, k_looks: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Cumulative size and successes at equally spaced looks for independent Bernoulli(p) units."""
    n = np.asarray(n, dtype=np.int64)
    p = np.asarray(p, dtype=float)
    m = np.stack([np.round(n * (k + 1) / k_looks).astype(np.int64) for k in range(k_looks)], axis=1)
    m[:, -1] = n
    inc_n = np.diff(np.concatenate([np.zeros((len(n), 1), dtype=np.int64), m], axis=1), axis=1)
    inc_c = rng.binomial(inc_n, p[:, None])
    return m, np.cumsum(inc_c, axis=1)


def repeated_ci(c_a: float, n_a: float, c_b: float, n_b: float, b_k: float) -> tuple[float, float, float, float]:
    """Difference B − A, its unpooled standard error, and the repeated confidence interval estimate ± b_k × SE."""
    pa, pb = c_a / n_a, c_b / n_b
    se = float(np.sqrt(pa * (1 - pa) / n_a + pb * (1 - pb) / n_b))
    d = pb - pa
    return d, se, d - b_k * se, d + b_k * se
