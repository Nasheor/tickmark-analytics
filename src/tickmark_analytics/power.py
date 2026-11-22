"""Sample size for the pre-registered two-proportion test, with the inflation of the sequential design.

The fixed-sample size per arm uses the normal approximation with the pooled variance under the null
and the unpooled variance under the alternative. The sequential maximum is that size times the
inflation factor of the boundary (``boundary.inflation_factor``). ``statsmodels`` gives an independent
cross-check through Cohen's h.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from functools import lru_cache

import numpy as np
from scipy import stats
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize

from . import boundary

ALPHA = 0.05
POWER = 0.80
LOOKS = 5
MDE_RELATIVE = 0.20
P0_PLANNING = 0.10  # placeholder until the beacon has run for 14 days (pre-registration)


def n_fixed_per_arm(p0: float, mde_relative: float = MDE_RELATIVE, alpha: float = ALPHA, power: float = POWER) -> float:
    """Fixed-sample size per arm for a two-sided two-proportion z-test (not rounded)."""
    p1 = p0 * (1 + mde_relative)
    pbar = (p0 + p1) / 2
    za = stats.norm.ppf(1 - alpha / 2)
    zb = stats.norm.ppf(power)
    num = za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))
    return num**2 / (p1 - p0) ** 2


def n_fixed_cohens_h(p0: float, mde_relative: float = MDE_RELATIVE, alpha: float = ALPHA, power: float = POWER) -> float:
    """The same size from statsmodels with the arcsine effect size, as a cross-check."""
    h = abs(proportion_effectsize(p0 * (1 + mde_relative), p0))
    return float(NormalIndPower().solve_power(effect_size=h, alpha=alpha, power=power, ratio=1.0, alternative="two-sided"))


@dataclass
class Design:
    p0: float
    mde_relative: float
    alpha: float
    power: float
    looks: int
    information_times: list[float]
    boundary: list[float]
    inflation_factor: float
    n_fixed_per_arm: int
    n_per_arm: int
    n_fixed_cohens_h: int
    look_sizes_per_arm: list[int]

    def to_dict(self) -> dict:
        return asdict(self)


@lru_cache(maxsize=256)
def design(p0: float = P0_PLANNING, mde_relative: float = MDE_RELATIVE, alpha: float = ALPHA,
           power: float = POWER, looks: int = LOOKS) -> Design:
    t = np.arange(1, looks + 1) / looks
    b = boundary.spending_boundary(t, alpha)
    r = boundary.inflation_factor(t, b, alpha, power)
    nf = n_fixed_per_arm(p0, mde_relative, alpha, power)
    n = math.ceil(nf * r)
    return Design(
        p0=p0, mde_relative=mde_relative, alpha=alpha, power=power, looks=looks,
        information_times=[round(float(x), 4) for x in t],
        boundary=[round(float(x), 4) for x in b],
        inflation_factor=round(float(r), 4),
        n_fixed_per_arm=math.ceil(nf),
        n_per_arm=n,
        n_fixed_cohens_h=math.ceil(n_fixed_cohens_h(p0, mde_relative, alpha, power)),
        look_sizes_per_arm=[math.ceil(n * float(x)) for x in t],
    )


def days_to_sample(n_per_arm: int, visits_per_day: float | None) -> float | None:
    """Days until both arms reach n per arm at the given traffic, None when there is no traffic."""
    if not visits_per_day or visits_per_day <= 0:
        return None
    return 2 * n_per_arm / visits_per_day
