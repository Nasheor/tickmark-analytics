"""Boundary and sample-size values against published numbers (acceptance criterion 4)."""
import numpy as np
import pytest

from tickmark_analytics import boundary, power

PUBLISHED_LD_OBF_5 = [4.877, 3.357, 2.680, 2.290, 2.031]  # Lan-DeMets O'Brien-Fleming, 5 looks, two-sided 0.05
T5 = np.arange(1, 6) / 5


@pytest.fixture(scope="module")
def ld5():
    return boundary.lan_demets_obf(5, 0.05)


def test_lan_demets_obf_matches_published_within_0_02(ld5):
    assert np.max(np.abs(ld5 - np.array(PUBLISHED_LD_OBF_5))) < 0.02


def test_lan_demets_obf_matches_published_to_three_decimals(ld5):
    assert np.max(np.abs(ld5 - np.array(PUBLISHED_LD_OBF_5))) < 0.001


def test_total_alpha_is_spent_exactly(ld5):
    assert boundary.crossing_probabilities(T5, ld5).sum() == pytest.approx(0.05, abs=1e-9)


def test_classic_obf_constant_and_inflation_match_jennison_turnbull():
    c, b = boundary.classic_obf(5, 0.05)
    assert c == pytest.approx(2.040, abs=0.002)
    assert boundary.inflation_factor(T5, b) == pytest.approx(1.028, abs=0.002)


def test_one_look_is_the_fixed_test():
    assert boundary.lan_demets_obf(1, 0.05)[0] == pytest.approx(1.959964, abs=1e-5)


def test_power_of_the_design_at_its_drift(ld5):
    th = boundary.drift_for_power(T5, ld5, 0.80)
    assert boundary.power(T5, ld5, th) == pytest.approx(0.80, abs=1e-8)
    assert 1.0 < boundary.inflation_factor(T5, ld5) < 1.05


def test_sample_size_formula_and_statsmodels_agree_within_one_percent():
    for p0 in (0.02, 0.05, 0.10, 0.30):
        a = power.n_fixed_per_arm(p0)
        b = power.n_fixed_cohens_h(p0)
        assert abs(a - b) / a < 0.01


def test_design_record():
    d = power.design(0.10)
    assert d.n_per_arm >= d.n_fixed_per_arm
    assert d.look_sizes_per_arm[-1] == d.n_per_arm
    assert power.days_to_sample(d.n_per_arm, 0) is None
    assert power.days_to_sample(100, 10) == 20
