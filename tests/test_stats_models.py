"""A/B test statistics and the exploratory regression module."""

import math

import numpy as np
import pandas as pd
import pytest

from src.mi.analytics import abtest, regression


# ---------------------------------------------------------------- A/B tests
def test_wilson_interval_known_values():
    lo, hi = abtest.wilson_interval(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=1e-4)
    lo, hi = abtest.wilson_interval(81, 263)
    assert (lo, hi) == pytest.approx((0.2553, 0.3662), abs=1e-3)
    assert abtest.wilson_interval(0, 0) == (None, None)


def test_newcombe_interval_matches_published_example():
    # Newcombe (1998), example (a): 56/70 vs 48/80 -> difference 0.2000, interval 0.0524 to 0.3339.
    lo, hi = abtest.newcombe_interval(48, 80, 56, 70)
    assert lo == pytest.approx(0.0524, abs=1e-3) and hi == pytest.approx(0.3339, abs=1e-3)


def test_fisher_exact_matches_known_value():
    # Lady tasting tea: [[3, 1], [1, 3]] two-sided p = 0.4857
    assert abtest.fisher_exact(3, 4, 1, 4) == pytest.approx(0.4857, abs=1e-4)
    assert abtest.fisher_exact(0, 10, 0, 10) == pytest.approx(1.0)


def test_z_test_used_for_large_samples_and_result_fields():
    r = abtest.analyze_ab(10000, 1000, 10000, 1100)
    assert r.test.startswith("Two-proportion z-test")
    pooled = 2100 / 20000
    z = (0.11 - 0.10) / math.sqrt(pooled * (1 - pooled) * (2 / 10000))
    assert r.statistic == pytest.approx(z) and r.p_value == pytest.approx(2 * abtest.norm_sf(z))
    assert r.absolute_lift == pytest.approx(0.01) and r.relative_lift == pytest.approx(0.10)
    assert r.distinguishable is True
    assert r.absolute_lift_ci[0] > 0
    assert not any("winner" in s.lower() and "no winner" not in s.lower() for s in r.interpretation)
    assert any("No winner is declared" in s for s in r.interpretation)


def test_small_sample_and_zero_conversions_are_safe():
    r = abtest.analyze_ab(182, 0, 176, 1)
    assert r.test.startswith("Fisher's exact")
    assert r.relative_lift is None and r.relative_lift_ci == (None, None)
    assert r.control_ci[0] == 0.0
    assert r.distinguishable is False
    w = " ".join(r.warnings)
    assert "Fewer than 20 conversions" in w and "zero conversions" in w
    assert "Small sample" in " ".join(abtest.analyze_ab(40, 1, 40, 3).warnings)
    r0 = abtest.analyze_ab(50, 0, 50, 0)
    assert r0.p_value == pytest.approx(1.0) and r0.absolute_lift == 0
    assert "no information" in " ".join(r0.warnings)


def test_higher_rate_alone_does_not_make_a_distinguishable_result():
    r = abtest.analyze_ab(200, 20, 200, 24)        # treatment higher, but tiny sample
    assert r.treatment_rate > r.control_rate and r.distinguishable is False
    assert any("cannot distinguish" in s for s in r.interpretation)


def test_srm_and_observational_handling():
    r = abtest.analyze_ab(6000, 600, 4000, 420)
    assert r.srm["flag"] and any("Sample ratio mismatch" in w for w in r.warnings)
    o = abtest.analyze_ab(4300, 95, 2150, 75, design_type="observational")
    assert not o.srm["flag"] and any("Observational comparison" in w for w in o.warnings)
    assert any("does not show cause" in s for s in o.interpretation)


@pytest.mark.parametrize("args", [(0, 0, 10, 1), (10, 11, 10, 1), (10, -1, 10, 1), (10.5, 1, 10, 1)])
def test_invalid_inputs_raise(args):
    with pytest.raises(ValueError):
        abtest.analyze_ab(*args)


def test_invalid_design_raises():
    with pytest.raises(ValueError):
        abtest.analyze_ab(10, 1, 10, 1, design_type="quasi")


# ---------------------------------------------------------------- Regression
def _synthetic_weekly(n=104, seed=3):
    rng = np.random.default_rng(seed)
    weeks = pd.date_range("2024-01-01", periods=n, freq="W-MON")
    a = rng.uniform(5, 15, n)
    b = rng.uniform(0, 10, n)
    promo = rng.integers(0, 3, n).astype(float)
    trend = np.arange(n, dtype=float)
    y = 50 + 3.0 * a + 1.5 * b + 4.0 * promo + 0.1 * trend + rng.normal(0, 2, n)
    return pd.DataFrame({"week_start": weeks, "bookings": y, "revenue": y * 2500, "spend_search": a, "spend_social": b,
                         "promo_days": promo, "trend": trend})


def test_regression_recovers_known_coefficients_with_chronological_split():
    t = _synthetic_weekly()
    rep = regression.run_model(t, ["spend_search", "spend_social", "promo_days", "trend"], "bookings")
    c = rep.coefficients.set_index("input")["coefficient"]
    assert c["spend_search"] == pytest.approx(3.0, abs=0.3)
    assert c["spend_social"] == pytest.approx(1.5, abs=0.3)
    assert rep.n_train + rep.n_test == len(t)
    assert rep.train_period[1] < rep.test_period[0]                      # training weeks all precede test weeks
    assert (rep.predictions["set"].iloc[:rep.n_train] == "train").all()
    assert rep.test_metrics["r2"] > 0.8
    assert not rep.backtest.empty and rep.backtest["test_start"].is_monotonic_increasing
    assert "not a marketing mix model" in " ".join(rep.limitations).lower()
    assert "not a validated marketing mix model" in regression.MODEL_LABEL.lower()


def test_regression_blocks_leakage_features():
    t = _synthetic_weekly()
    t["visitors"] = t["bookings"] * 40
    with pytest.raises(ValueError, match="blocked"):
        regression.run_model(t, ["spend_search", "visitors"], "bookings")
    assert regression.check_features(["revenue", "conversions"])
    assert "visitors" not in regression.allowed_features(t)


def test_regression_refuses_too_little_data_and_constant_inputs():
    with pytest.raises(ValueError, match="Not enough weeks"):
        regression.run_model(_synthetic_weekly(n=20), ["spend_search"], "bookings")
    t = _synthetic_weekly()
    t["flat"] = 1.0
    t = t.rename(columns={"flat": "spend_flat"})
    with pytest.raises(ValueError, match="do not vary"):
        regression.run_model(t, ["spend_search", "spend_flat"], "bookings")
    with pytest.raises(ValueError):
        regression.run_model(t, [], "bookings")


def test_regression_diagnostics_present():
    rep = regression.run_model(_synthetic_weekly(), ["spend_search", "spend_social"], "bookings")
    assert 1.0 < rep.diagnostics["durbin_watson"] < 3.0
    assert set(rep.diagnostics["vif"]) == {"spend_search", "spend_social"}
    assert all(v < 5 for v in rep.diagnostics["vif"].values())
    assert rep.coefficients["std_error_hac"].gt(0).all()


def test_build_weekly_from_travel_data_drops_partial_weeks():
    from src.mi import travel_data
    from src.mi.analytics import yoy
    from src.mi.analytics.validation import validate_performance_csv
    camp = travel_data.simulate()[travel_data.TRAVEL_CAMPAIGN]
    df, _ = validate_performance_csv(camp.to_csv(index=False))
    t, labels = regression.build_weekly(yoy.from_performance(df))
    assert len(t) == 104                         # 2024-01-01 is a Monday; the final 3-day week is dropped
    assert "spend_paid_search" in t and "promo_days" in t and "holiday_days" in t
    assert t["bookings"].sum() < camp["bookings"].sum()          # partial week excluded, never padded
    assert all(f in labels for f in regression.allowed_features(t))
