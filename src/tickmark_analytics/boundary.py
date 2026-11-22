"""Group-sequential boundaries computed numerically.

The score process S(t) = Z(t) × √t is Brownian motion with drift θ in information time. The
probability of crossing a two-sided boundary at each look is computed by recursive numerical
integration of the density of S over the continuation region (Armitage, McPherson and Rowe 1969).
The integration uses Simpson's rule on a fine grid, so the results are deterministic.

``lan_demets_obf`` returns the Lan-DeMets O'Brien-Fleming alpha-spending boundary in the per-side form
of pre-registration amendment 1. ``classic_obf``
returns the original O'Brien-Fleming boundary c × √(K ÷ k) with c solved for the total alpha.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import optimize, stats

GRID = 801  # odd, for Simpson's rule


def _simpson_weights(n: int, h: float) -> np.ndarray:
    w = np.ones(n)
    w[1:-1:2] = 4
    w[2:-1:2] = 2
    return w * h / 3


def obf_spending(t: np.ndarray | float, alpha: float = 0.05) -> np.ndarray:
    """Two-sided alpha spent by time t under the per-side Lan-DeMets O'Brien-Fleming form (amendment 1).

    Each side spends alpha_side(t) = 2 − 2Φ(z(1 − α/4) ÷ √t), which reaches α/2 at t = 1. The two-sided
    total is twice that. This is the form behind the published tables and gsDesign ``sfLDOF``.
    """
    t = np.asarray(t, dtype=float)
    z = stats.norm.ppf(1 - alpha / 4)
    return 2 * (2 - 2 * stats.norm.cdf(z / np.sqrt(t)))


def obf_spending_two_sided_form(t: np.ndarray | float, alpha: float = 0.05) -> np.ndarray:
    """The form written in pre-registration version 1, alpha(t) = 2 − 2Φ(z(1 − α/2) ÷ √t) for |Z|. Kept for the record."""
    t = np.asarray(t, dtype=float)
    z = stats.norm.ppf(1 - alpha / 2)
    return 2 - 2 * stats.norm.cdf(z / np.sqrt(t))


@dataclass
class _State:
    grid: np.ndarray
    weights: np.ndarray
    density: np.ndarray
    t: float


def crossing_probabilities(t: np.ndarray, b: np.ndarray, theta: float = 0.0) -> np.ndarray:
    """Probability of first crossing |Z| ≥ b(k) at each look k, for drift θ per unit of information.

    ``t`` are the information times of the looks (increasing, the last one is usually 1).
    ``b`` are the boundary values on the Z scale.
    """
    t = np.asarray(t, dtype=float)
    b = np.asarray(b, dtype=float)
    out = np.zeros(len(t))
    state: _State | None = None
    for k in range(len(t)):
        out[k], state = _step(state, t[k], b[k], theta)
    return out


def _step(state: _State | None, tk: float, bk: float, theta: float) -> tuple[float, _State]:
    """Crossing probability at one look given the sub-density from the previous look, and the new sub-density."""
    c = bk * np.sqrt(tk)  # boundary on the S scale
    grid = np.linspace(-c, c, GRID)
    w = _simpson_weights(GRID, grid[1] - grid[0])
    if state is None:
        sd = np.sqrt(tk)
        mean = theta * tk
        cross = stats.norm.sf((c - mean) / sd) + stats.norm.cdf((-c - mean) / sd)
        dens = stats.norm.pdf((grid - mean) / sd) / sd
    else:
        dt = tk - state.t
        sd = np.sqrt(dt)
        u = state.grid
        mass = state.density * state.weights
        mean = u + theta * dt
        cross = float(np.sum(mass * (stats.norm.sf((c - mean) / sd) + stats.norm.cdf((-c - mean) / sd))))
        kern = stats.norm.pdf((grid[:, None] - mean[None, :]) / sd) / sd
        dens = kern @ mass
    return float(cross), _State(grid, w, dens, tk)


def spending_boundary(t: np.ndarray, alpha: float = 0.05, spend=obf_spending) -> np.ndarray:
    """Two-sided boundary values on the Z scale so that the alpha spent by look k equals spend(t(k))."""
    t = np.asarray(t, dtype=float)
    cum = spend(t, alpha)
    inc = np.diff(np.concatenate([[0.0], cum]))
    b = np.zeros(len(t))
    state: _State | None = None
    for k in range(len(t)):
        target = inc[k]

        def gap(x: float, s=state, tk=t[k], tgt=target) -> float:
            return _step(s, tk, x, 0.0)[0] - tgt

        b[k] = optimize.brentq(gap, 0.5, 12.0, xtol=1e-10)
        _, state = _step(state, t[k], b[k], 0.0)
    return b


def lan_demets_obf(k_looks: int = 5, alpha: float = 0.05, spend=obf_spending) -> np.ndarray:
    """Boundary for k equally spaced looks with the O'Brien-Fleming spending function."""
    t = np.arange(1, k_looks + 1) / k_looks
    return spending_boundary(t, alpha, spend)


def classic_obf(k_looks: int = 5, alpha: float = 0.05) -> tuple[float, np.ndarray]:
    """Original O'Brien-Fleming boundary c × √(K ÷ k). Returns c and the K boundary values."""
    t = np.arange(1, k_looks + 1) / k_looks

    def gap(c: float) -> float:
        return crossing_probabilities(t, c * np.sqrt(t[-1] / t), 0.0).sum() - alpha

    c = optimize.brentq(gap, 1.5, 4.0, xtol=1e-10)
    return float(c), c * np.sqrt(t[-1] / t)


def power(t: np.ndarray, b: np.ndarray, theta: float) -> float:
    """Probability of crossing at any look for drift θ."""
    return float(crossing_probabilities(t, b, theta).sum())


def drift_for_power(t: np.ndarray, b: np.ndarray, target: float = 0.80) -> float:
    """Drift θ (Z at full information under the alternative) that gives the target power."""
    return float(optimize.brentq(lambda th: power(t, b, th) - target, 0.0, 10.0, xtol=1e-10))


def inflation_factor(t: np.ndarray, b: np.ndarray, alpha: float = 0.05, target_power: float = 0.80) -> float:
    """Maximum sample size of the sequential design divided by the fixed-sample size, for the same power."""
    fixed = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(target_power)
    return (drift_for_power(t, b, target_power) / fixed) ** 2


def expected_information(t: np.ndarray, b: np.ndarray, theta: float) -> float:
    """Expected information at stopping, as a share of the maximum, for drift θ."""
    p = crossing_probabilities(t, b, theta)
    stop_at = p.copy()
    stop_at[-1] = 1 - p[:-1].sum()
    return float(np.sum(stop_at * np.asarray(t)))
