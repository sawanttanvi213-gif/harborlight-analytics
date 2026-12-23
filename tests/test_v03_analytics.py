"""v0.3 analytics: scenarios, periods, forecasting, MMM, optimizer, power, funnel, offers, recommendations."""

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.mi import travel_data, travel_mmm
from src.mi.analytics import (abtest, cohorts, forecasting, funnel, mmm, offers, optimizer, periods, scenarios, yoy)
from src.mi.analytics.datasets import validate_dataset
from src.mi.analytics.validation import validate_performance_csv

DATA = travel_data.DATA_DIR


@pytest.fixture(scope="module")
def frames():
    camp_text = (DATA / travel_data.TRAVEL_CAMPAIGN).read_text(encoding="utf-8")
    df, _ = validate_performance_csv(camp_text)
    camp = yoy.from_performance(df)
    j, _ = validate_dataset("journey", (DATA / travel_data.TRAVEL_JOURNEY).read_text(encoding="utf-8"))
    o, _ = validate_dataset("offer", (DATA / travel_data.TRAVEL_OFFER).read_text(encoding="utf-8"))
    c, _ = validate_dataset("cohort", (DATA / travel_data.TRAVEL_COHORT).read_text(encoding="utf-8"))
    return {"camp": camp, "journey": j, "offer": o, "cohort": c}


@pytest.fixture(scope="module")
def base(frames):
    return scenarios.build_baseline(frames["journey"], frames["camp"], date(2025, 1, 1), date(2025, 12, 31))


# ---------------------------------------------------------------- scenarios
def test_baseline_reconciles_with_source_files(frames, base):
    c, j = frames["camp"], frames["journey"]
    w = c[c["date"].dt.year == 2025]
    jw = j[(j["week_start"].dt.date >= date(2025, 1, 1)) & (j["week_start"].dt.date <= date(2025, 12, 31))]
    # Funnel volumes come from the weekly journey file; booking value and discount rates from the daily campaign file.
    assert base.bookings == pytest.approx(float(jw["complete_booking"].sum()))
    assert base.abv == pytest.approx(float(w["revenue"].sum()) / float(w["conversions"].sum()), rel=1e-9)
    assert base.discount_cost / base.revenue == pytest.approx(float(w["discount_cost"].sum()) / float(w["revenue"].sum()))
    assert base.gross == pytest.approx(base.revenue + base.discount_cost, rel=1e-9)   # revenue is net of discount
    assert base.spend == pytest.approx(float(w["spend"].sum()))


def test_no_change_levers_project_zero(base):
    p = scenarios.project(base, scenarios.Levers(), margin=0.3)
    assert all(abs(v or 0) < 1e-6 for v in p.incremental.values())


def test_waterfall_sums_to_total_no_double_counting(base):
    lv = scenarios.Levers(step_pp={"complete_booking": 1.0, "compare_cabins": 0.5}, returning_conversion_pp=0.25,
                          abv_pct=2.0, discount_rate_pp=-0.5)
    p = scenarios.project(base, lv, margin=0.3)
    assert p.waterfall["net_revenue"].sum() == pytest.approx(p.incremental["net_revenue"], rel=1e-9)
    assert p.waterfall["bookings"].sum() == pytest.approx(p.incremental["bookings"], rel=1e-9)


def test_overall_and_step_levers_cannot_be_combined(base):
    with pytest.raises(ValueError):
        scenarios.project(base, scenarios.Levers(overall_conversion_pp=0.1, step_pp={"complete_booking": 1}))


def test_completion_lift_uses_eligible_population(base):
    lv = scenarios.Levers(step_pp={"complete_booking": 1.0})
    p = scenarios.project(base, lv)
    starts = sum(st["start_booking"] for st in base.stages.values())
    assert p.incremental["bookings"] == pytest.approx(starts * 0.01, rel=1e-6)   # +1 pp of people who start booking


def test_scenarios_scale_and_break_even(base):
    s = scenarios.scenario_set(base, scenarios.Levers(step_pp={"complete_booking": 1.0}), 0.3)
    assert list(s["lever_scale"]) == [0.5, 1.0, 1.5]
    b = s["incremental_bookings"].to_numpy()
    assert b[0] == pytest.approx(b[1] / 2, rel=1e-6) and b[2] == pytest.approx(b[1] * 1.5, rel=1e-6)
    be = scenarios.break_even(base, "complete_booking", 50_000, 0.3)
    assert be["required_pp"] * be["contribution_per_pp"] == pytest.approx(50_000)


def test_discount_cut_lowers_cost_without_volume_change_by_default(base):
    p = scenarios.project(base, scenarios.Levers(discount_rate_pp=-1.0), margin=0.3)
    assert p.incremental["bookings"] == 0 and p.incremental["discount_cost"] < 0
    assert p.incremental["net_revenue"] == pytest.approx(-p.incremental["discount_cost"], rel=1e-9)


# ---------------------------------------------------------------- periods
def test_lmdi_drivers_reconcile_exactly(frames):
    cmp = periods.compare(frames["camp"], date(2025, 1, 1), date(2025, 12, 31), "yoy")
    total = cmp.current["revenue"] - cmp.prior["revenue"]
    assert cmp.drivers["effect"].sum() == pytest.approx(total, abs=0.01)


def test_rate_change_reported_in_pp_and_segments_sum(frames):
    cmp = periods.compare(frames["camp"], date(2025, 1, 1), date(2025, 12, 31), "yoy")
    row = cmp.table.set_index("key").loc["conversion_rate"]
    assert row["change_unit"] == "pp"
    assert row["change"] == pytest.approx((row["current"] - row["prior"]) * 100)
    seg = periods.segment_decomposition(frames["camp"], cmp, "channel")
    assert seg["change"].sum() == pytest.approx(cmp.current["revenue"] - cmp.prior["revenue"], abs=0.01)


def test_mom_handles_month_lengths_and_partial_periods(frames):
    cmp = periods.compare(frames["camp"], date(2025, 3, 1), date(2025, 3, 31), "mom")
    assert cmp.prior_window == (date(2025, 2, 1), date(2025, 2, 28))
    assert any("different lengths" in n for n in cmp.notes)
    part = periods.compare(frames["camp"], date(2025, 12, 1), date(2026, 1, 15), "custom",
                           (date(2024, 12, 1), date(2025, 1, 15)))
    assert part.status == "partial"


def test_roas_only_for_paid_channels(frames):
    t = periods.channel_table(frames["camp"], date(2025, 1, 1), date(2025, 12, 31)).set_index("channel")
    for ch in ("Email", "Organic Search"):
        if ch in t.index:
            assert t.loc[ch, "roas"] is None or pd.isna(t.loc[ch, "roas"])
    assert t.loc["Paid Search", "roas"] > 0


# ---------------------------------------------------------------- forecasting
@pytest.fixture(scope="module")
def fc(frames):
    return forecasting.run_forecast(frames["camp"], "bookings")


def test_forecast_split_is_chronological_and_untouched(fc):
    t = fc.table
    order = {"train": 0, "validation": 1, "test": 2}
    codes = t["split"].map(order).to_numpy()
    assert (np.diff(codes) >= 0).all()
    assert (t["split"] == "test").sum() == 12 and (t["split"] == "validation").sum() == 12


def test_forecast_features_have_no_same_week_leakage(fc):
    assert "bookings" not in fc.features and "revenue" not in fc.features
    assert all(not f.endswith("_lag0") for f in fc.features)
    assert "lag52" not in fc.features or fc.selected == "seasonal_naive"


def test_selected_model_beats_naive_or_is_naive(fc):
    m = fc.metrics.set_index(["model", "split"])
    if fc.selected != "seasonal_naive":
        assert m.loc[(fc.selected, "validation"), "wape"] < m.loc[("seasonal_naive", "validation"), "wape"]


def test_future_forecast_has_widening_intervals(fc, frames):
    f = forecasting.future_forecast(fc, frames["camp"], 4)
    assert len(f) == 4 and (f["low_80"] <= f["forecast"]).all() and (f["forecast"] <= f["high_80"]).all()
    width = (f["high_80"] - f["low_80"]).to_numpy()
    assert (np.diff(width) >= -1e-9).all()


# ---------------------------------------------------------------- MMM and optimizer
@pytest.fixture(scope="module")
def mmm_res():
    data, truth = travel_mmm.generate()
    true_params = {c: (p["theta"], p["K"], p["s"]) for c, p in travel_mmm.TRUE_PARAMS.items()}
    return mmm.run_mmm(data, truth=truth, bootstrap_reps=20, fixed_params=true_params)


def test_synthetic_mmm_data_is_reproducible():
    a, ta = travel_mmm.generate()
    b, tb = travel_mmm.generate()
    pd.testing.assert_frame_equal(a, b)
    assert len(a) == 156 and (a["data_label"] == "synthetic_fictional").all()


def test_mmm_transforms_behave():
    x = np.array([10.0, 0, 0, 0, 0])
    ad = mmm.media_feature(x, 0.5, 1e9, 1.0)   # huge K: roughly linear region
    assert ad[0] > ad[1] > ad[2] > 0            # carryover decays
    assert travel_mmm.hill(np.array([1.0]), 1.0, 1.0)[0] == pytest.approx(0.5)


def test_mmm_recovers_truth_with_true_transforms_and_beats_naive(mmm_res):
    data, truth = travel_mmm.generate()
    modeled_media = sum(v[-52:].sum() for v in mmm_res.contributions.values())
    assert modeled_media == pytest.approx(truth["true_media_bookings"].to_numpy()[-52:].sum(), rel=0.15)
    r = mmm_res.roas.set_index("key")
    # Per channel, even the true transforms leave sizeable errors (paid social is overstated): documented limitation.
    for c in mmm_res.channels:
        assert r.loc[c, "incremental_roas"] == pytest.approx(r.loc[c, "true_incremental_roas"], rel=0.5)
    assert mmm_res.test_metrics["wape"] < mmm_res.naive_test_metrics["wape"]
    assert mmm_res.gate["passed"]


def test_mmm_decomposition_adds_up(mmm_res):
    total = mmm_res.baseline + sum(mmm_res.contributions.values())
    np.testing.assert_allclose(total, mmm_res.fitted, rtol=1e-8)


def test_mmm_requires_enough_weeks():
    data, _ = travel_mmm.generate()
    with pytest.raises(ValueError):
        mmm.run_mmm(data.head(80))


def test_optimizer_respects_budget_bounds_and_locks(mmm_res):
    budget = sum(mmm_res.current_spend(c) for c in mmm_res.channels)
    b = optimizer.default_bounds(mmm_res)
    lock = {"paid_search": mmm_res.current_spend("paid_search")}
    a = optimizer.optimize(mmm_res, budget, b, lock, "bookings")
    t = a.table.set_index("key")
    assert t["proposed_spend"].sum() == pytest.approx(budget, rel=1e-6)
    assert t.loc["paid_search", "proposed_spend"] == pytest.approx(lock["paid_search"])
    for c in mmm_res.channels:
        assert b[c][0] - 1e-6 <= t.loc[c, "proposed_spend"] <= b[c][1] + 1e-6
    assert a.totals["incremental_bookings"] >= -1e-6       # never worse than the current split on the model


def test_optimizer_refuses_bad_inputs_and_failed_gate(mmm_res):
    with pytest.raises(ValueError):
        optimizer.optimize(mmm_res, -5)
    with pytest.raises(ValueError):
        optimizer.optimize(mmm_res, 10_000, objective="contribution", margin=None)
    import copy
    bad = copy.copy(mmm_res)
    bad.gate = {"passed": False, "issues": ["test"]}
    with pytest.raises(ValueError):
        optimizer.optimize(bad, 10_000)


def test_optimizer_warns_on_extrapolation(mmm_res):
    budget = sum(optimizer.default_bounds(mmm_res)[c][1] for c in mmm_res.channels) * 1.5
    bounds = {c: (0, v[1] * 3) for c, v in optimizer.default_bounds(mmm_res).items()}
    a = optimizer.optimize(mmm_res, budget, bounds)
    assert any("observed" in w.lower() for w in a.warnings)


# ---------------------------------------------------------------- experiment planning
def test_sample_size_matches_textbook_value():
    ss = abtest.sample_size_per_arm(0.10, 0.02, 0.05, 0.8)
    assert 3800 <= ss["control_n"] <= 3850          # ~3,841 per arm for 10% -> 12%
    assert abtest.norm_ppf(0.975) == pytest.approx(1.959964, abs=1e-6)
    rel = abtest.sample_size_per_arm(0.10, 0.20, mde_type="relative")
    assert rel["control_n"] == ss["control_n"]


def test_power_and_duration():
    ss = abtest.sample_size_per_arm(0.23, 0.02)
    p = abtest.achieved_power(ss["control_n"], ss["treatment_n"], 0.23, 0.25)
    assert p == pytest.approx(0.80, abs=0.01)
    assert abtest.duration_days(ss["total_n"], 1000) == math.ceil(ss["total_n"] / 1000)
    with pytest.raises(ValueError):
        abtest.sample_size_per_arm(0.99, 0.05)


def test_inconclusive_wording_never_suggests_extending_for_significance():
    r = abtest.analyze_ab(1000, 100, 1000, 104, "randomized_ab")
    text = " ".join(r.interpretation).lower()
    assert "inconclusive" in text and "do not extend" in text and "winner" not in text.replace("no winner", "")


# ---------------------------------------------------------------- funnel, customers, offers
def test_largest_absolute_and_relative_losses_differ(frames):
    j = frames["journey"]
    t = funnel.funnel_table(j[j["week_start"].dt.year == 2025])
    l = funnel.largest_losses(t)
    drops = t["drop_off"].iloc[1:].astype(float)
    assert l["absolute_loss"] == pytest.approx(drops.max())
    assert l["relative_rate"] == pytest.approx(t["drop_off_pct"].iloc[1:].astype(float).max())
    assert l["same_step"] is False


def test_loyalty_compared_only_within_returning(frames):
    el = offers.eligibility(frames["offer"]).set_index("offer_type")
    assert el.loc["Loyalty Offer", "eligible_population"] == "returning customers only"
    fc_ = offers.fair_comparison(frames["offer"])
    assert set(fc_["customer_type"]) == {"returning"}
    r = fc_.set_index("offer_type").loc["Loyalty Offer"]
    assert r["diff_low_pp"] <= r["difference_vs_no_offer_pp"] <= r["diff_high_pp"]


def test_cohort_retention_excludes_censored_cohorts(frames):
    ret = cohorts.cohort_retention(frames["cohort"])
    data_end = frames["cohort"]["booking_date"].max()
    for q in ret["cohort"]:
        assert pd.Period(q).end_time.normalize() + pd.Timedelta(days=365) <= data_end
    rr = cohorts.repeat_rate(frames["cohort"], date(2025, 1, 1), date(2025, 12, 31))
    assert 0 < rr["repeat_rate"] < 1


def test_incremental_conversion_reported_in_percentage_points(base):
    p = scenarios.project(base, scenarios.Levers(step_pp={"complete_booking": 1.0}))
    expected_pp = p.incremental["bookings"] / p.baseline["visitors"] * 100
    assert p.incremental["conversion_rate"] == pytest.approx(expected_pp, rel=1e-6)
    assert p.incremental["conversion_rate"] < 1      # about +0.08 pp, not +8
