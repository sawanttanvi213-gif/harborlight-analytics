"""YoY, cohort, funnel and offer calculations (deterministic analytics added in v0.2)."""

from datetime import date
from functools import lru_cache

import pandas as pd
import pytest

from src.mi import travel_data
from src.mi.analytics import cohorts, funnel, offers, yoy
from src.mi.analytics.datasets import JOURNEY_STAGES


@lru_cache(maxsize=1)
def _sim():
    return travel_data.simulate()


def _daily(rows):
    df = pd.DataFrame(rows, columns=["date", "channel", "campaign", "customer_type", "offer_type", "visitors",
                                     "conversions", "revenue", "spend"])
    df["date"] = pd.to_datetime(df["date"])
    return df


# ------------------------------------------------------------------ YoY
def test_yoy_compares_equivalent_windows_and_reports_pp_change():
    df = _daily([
        ("2024-03-01", "Email", "E1", "first_time", "No Offer", 1000, 20, 2000.0, 100.0),
        ("2025-03-01", "Email", "E1", "first_time", "No Offer", 1000, 30, 3300.0, 150.0),
        ("2025-03-02", "Email", "E1", "first_time", "No Offer", 500, 5, 500.0, 0.0),   # outside window
    ])
    r = yoy.yoy_compare(df, date(2025, 3, 1), date(2025, 3, 1))
    assert r.prior_window == (date(2024, 3, 1), date(2024, 3, 1))
    assert r.current["revenue"] == 3300 and r.prior["revenue"] == 2000
    assert r.changes["revenue"] == pytest.approx(0.65)
    assert r.changes["spend"] == pytest.approx(0.5)
    assert r.current["conversion_rate"] == pytest.approx(0.03) and r.prior["conversion_rate"] == pytest.approx(0.02)
    assert r.changes["conversion_rate"] == pytest.approx(1.0)        # +1.0 percentage point, not +50%
    assert r.current["avg_booking_value"] == pytest.approx(110.0)
    assert r.status == "ok"


def test_yoy_missing_prior_year_is_not_estimated():
    df = _daily([("2025-06-01", "Email", "E1", "first_time", "No Offer", 100, 2, 200.0, 10.0)])
    r = yoy.yoy_compare(df, date(2025, 6, 1), date(2025, 6, 1))
    assert r.status == "no_prior_data" and r.prior is None
    assert all(v is None for v in r.changes.values())
    assert any("Nothing has been estimated" in n for n in r.notes)


def test_yoy_leap_day_maps_to_feb_28_and_flags_unequal_days():
    ps, pe = yoy.prior_window(date(2024, 2, 1), date(2024, 2, 29))
    assert (ps, pe) == (date(2023, 2, 1), date(2023, 2, 28))
    df = _daily([("2025-02-28", "Email", "E1", "first_time", "No Offer", 10, 1, 100.0, 5.0),
                 ("2024-02-28", "Email", "E1", "first_time", "No Offer", 10, 1, 90.0, 5.0),
                 ("2024-02-29", "Email", "E1", "first_time", "No Offer", 10, 1, 80.0, 5.0)])
    r = yoy.yoy_compare(df, date(2025, 2, 1), date(2025, 2, 28))
    assert r.prior_window == (date(2024, 2, 1), date(2024, 2, 28))   # Feb 29, 2024 is outside the twin window
    assert r.prior["revenue"] == 90.0
    r2 = yoy.yoy_compare(df, date(2025, 1, 1), date(2025, 3, 1))
    assert r2.current_days == 60 and r2.prior_days == 61
    assert any("Leap-year adjustment" in n for n in r2.notes)
    assert "revenue_per_day" in r2.changes


def test_yoy_zero_denominators_give_none_not_errors():
    df = _daily([("2024-05-01", "Organic", "O1", "first_time", "No Offer", 0, 0, 0.0, 0.0),
                 ("2025-05-01", "Organic", "O1", "first_time", "No Offer", 0, 0, 0.0, 0.0)])
    r = yoy.yoy_compare(df, date(2025, 5, 1), date(2025, 5, 1))
    assert r.current["conversion_rate"] is None and r.current["avg_booking_value"] is None
    assert r.changes["revenue"] is None and r.changes["conversion_rate"] is None


def test_yoy_partial_prior_coverage_is_flagged():
    df = _daily([("2024-01-01", "Email", "E1", "first_time", "No Offer", 10, 1, 10.0, 1.0)] +
                [(f"2025-01-0{d}", "Email", "E1", "first_time", "No Offer", 10, 1, 10.0, 1.0) for d in range(1, 8)])
    r = yoy.yoy_compare(df, date(2025, 1, 1), date(2025, 1, 7))
    assert r.status == "partial_prior" and r.prior_coverage == pytest.approx(1 / 7)


def test_yoy_filters_and_end_before_start():
    df = _daily([("2024-01-01", "Email", "E1", "first_time", "Early Booking", 10, 1, 10.0, 1.0),
                 ("2024-01-01", "Paid Search", "P1", "returning", "No Offer", 10, 1, 99.0, 1.0)])
    assert len(yoy.apply_filters(df, channels=["Email"])) == 1
    assert len(yoy.apply_filters(df, offer_types=["No Offer"], customer_types=["returning"])) == 1
    assert yoy.apply_filters(df, campaigns=[]).empty
    with pytest.raises(ValueError):
        yoy.yoy_compare(df, date(2024, 2, 1), date(2024, 1, 1))


def test_yoy_on_travel_data_reconciles_with_raw_sums():
    camp = _sim()[travel_data.TRAVEL_CAMPAIGN]
    from src.mi.analytics.validation import validate_performance_csv
    df, rep = validate_performance_csv(camp.to_csv(index=False))
    assert rep.rows_excluded == 0                       # customer_type/offer_type rows are not mistaken for duplicates
    a = yoy.from_performance(df)
    r = yoy.yoy_compare(a, date(2025, 1, 1), date(2025, 12, 31))
    raw24 = camp[camp["date"].str.startswith("2024")]
    assert r.prior["revenue"] == pytest.approx(raw24["revenue"].sum())
    assert r.prior["conversions"] == raw24["bookings"].sum()


# --------------------------------------------------------------- Cohorts
def _bookings(rows):
    df = pd.DataFrame(rows, columns=["booking_id", "booking_date", "customer_id", "customer_first_booking_date",
                                     "customer_type", "channel", "offer_type", "revenue"])
    df["booking_date"] = pd.to_datetime(df["booking_date"])
    df["customer_first_booking_date"] = pd.to_datetime(df["customer_first_booking_date"])
    return df


def test_cohort_classification_counts_each_customer_once():
    bk = _bookings([
        ("B1", "2025-02-01", "C1", "2025-02-01", "first_time", "Email", "No Offer", 1000.0),   # new in window
        ("B2", "2025-05-01", "C1", "2025-02-01", "returning", "Email", "No Offer", 500.0),    # repeat by same customer
        ("B3", "2025-03-01", "C2", "2021-06-01", "returning", "Paid Search", "Loyalty Offer", 2000.0),
        ("B4", "2024-12-31", "C3", "2024-12-31", "first_time", "Email", "No Offer", 700.0),   # outside window
    ])
    table, checks = cohorts.cohort_summary(bk, date(2025, 1, 1), date(2025, 12, 31))
    ft = table.set_index("customer_class").loc["first_time"]
    rt = table.set_index("customer_class").loc["returning"]
    assert ft["customers"] == 1 and ft["bookings"] == 2 and ft["revenue"] == 1500.0
    assert rt["customers"] == 1 and rt["bookings"] == 1 and rt["revenue"] == 2000.0
    assert ft["revenue_share"] == pytest.approx(1500 / 3500)
    assert checks["no_double_counting"] and checks["unique_customers"] == 2
    assert checks["repeat_bookings_by_first_time_customers"] == 1
    assert table["conversion_rate"].isna().all()       # no visitor denominator supplied


def test_cohort_conversion_rate_only_with_valid_denominator():
    bk = _bookings([("B1", "2025-02-01", "C1", "2025-02-01", "first_time", "Email", "No Offer", 1000.0)])
    table, _ = cohorts.cohort_summary(bk, date(2025, 1, 1), date(2025, 12, 31),
                                      {"first_time": (200.0, 4.0), "returning": (0.0, 0.0)})
    t = table.set_index("customer_class")
    assert t.loc["first_time", "conversion_rate"] == pytest.approx(0.02)
    assert pd.isna(t.loc["returning", "conversion_rate"])          # zero visitors -> no rate (never 0 or inf)


def test_cohort_on_travel_data_partitions_exactly():
    files = _sim()
    from src.mi.analytics.datasets import validate_dataset
    bk, rep = validate_dataset("cohort", files[travel_data.TRAVEL_COHORT].to_csv(index=False))
    assert rep.rows_excluded == 0
    table, checks = cohorts.cohort_summary(bk, date(2025, 1, 1), date(2025, 12, 31))
    assert checks["no_double_counting"]
    raw = files[travel_data.TRAVEL_COHORT]
    assert checks["bookings_total"] == raw["booking_date"].str.startswith("2025").sum()


def test_visitor_denominators_none_without_customer_type():
    camp = _daily([("2025-01-01", "Email", "E1", "first_time", "No Offer", 10, 1, 1.0, 1.0)]).drop(columns="customer_type")
    assert cohorts.visitor_denominators(camp, date(2025, 1, 1), date(2025, 1, 1)) is None


# ---------------------------------------------------------------- Funnel
def _journey(counts_rows):
    rows = [{"week_start": pd.Timestamp("2025-01-06"), "channel": ch, "customer_type": ct, "offer_type": "No Offer",
             **dict(zip(JOURNEY_STAGES, counts))} for ch, ct, counts in counts_rows]
    return pd.DataFrame(rows)


def test_funnel_stage_conversion_and_drop_off():
    j = _journey([("Email", "first_time", [1000, 600, 300, 150, 75, 30]),
                  ("Email", "returning", [1000, 700, 400, 250, 125, 70])])
    t = funnel.funnel_table(j)
    assert list(t["visitors"]) == [2000, 1300, 700, 400, 200, 100]
    assert t.loc[1, "step_conversion"] == pytest.approx(0.65) and t.loc[1, "drop_off"] == 700
    assert t.loc[5, "drop_off_pct"] == pytest.approx(0.5)
    assert funnel.overall_conversion(j) == pytest.approx(0.05)
    assert pd.isna(t.loc[0, "step_conversion"]) or t.loc[0, "step_conversion"] is None


def test_funnel_zero_entrants_and_validation():
    j = _journey([("Email", "first_time", [0, 0, 0, 0, 0, 0])])
    t = funnel.funnel_table(j)
    assert t["step_conversion"].iloc[1:].isna().all() and funnel.overall_conversion(j) is None
    assert funnel.friction_points(t) == []
    assert funnel.validate_counts({s: v for s, v in zip(JOURNEY_STAGES, [10, 12, 5, 4, 3, 1])})


def test_friction_points_are_labelled_hypotheses():
    j = _journey([("Email", "first_time", [1000, 900, 800, 200, 150, 100])])
    fr = funnel.friction_points(funnel.funnel_table(j))
    assert fr[0]["to_key"] == "review_offer" and fr[0]["drop_off_pct"] == pytest.approx(0.75)
    assert all("Hypothesis" in f["evidence_status"] for f in fr)


def test_step_conversion_by_segment():
    j = _journey([("Email", "first_time", [100, 50, 25, 10, 5, 1]), ("Search", "first_time", [100, 80, 40, 20, 10, 5])])
    by = funnel.step_conversion_by(j, "channel").set_index("channel")
    assert by.loc["Search", "to_browse_itineraries"] == pytest.approx(0.8)
    assert by.loc["Email", "overall_conversion"] == pytest.approx(0.01)


def test_travel_funnel_reconciles_with_campaign_bookings():
    f = _sim()
    assert f[travel_data.TRAVEL_JOURNEY]["complete_booking"].sum() == f[travel_data.TRAVEL_CAMPAIGN]["bookings"].sum()
    assert f[travel_data.TRAVEL_JOURNEY]["landing_page"].sum() == f[travel_data.TRAVEL_CAMPAIGN]["visitors"].sum()


# ---------------------------------------------------------------- Offers
def _offers(rows):
    return pd.DataFrame(rows, columns=["offer_type", "customer_type", "visitors", "bookings", "revenue", "discount_cost",
                                       "gross_booking_value"])


def test_offer_table_metrics_and_intervals():
    df = _offers([("Early Booking", "first_time", 1000, 30, 30000.0, 3000.0, 33000.0),
                  ("No Offer", "first_time", 2000, 40, 36000.0, 0.0, 36000.0)])
    t = offers.offer_table(df).set_index("offer_type")
    assert t.loc["Early Booking", "conversion_rate"] == pytest.approx(0.03)
    assert t.loc["Early Booking", "avg_booking_value"] == pytest.approx(1000.0)
    assert t.loc["Early Booking", "discount_per_booking"] == pytest.approx(100.0)
    assert t.loc["Early Booking", "discount_pct_of_gross"] == pytest.approx(3000 / 33000)
    assert t.loc["Early Booking", "cr_low"] < 0.03 < t.loc["Early Booking", "cr_high"]


def test_offer_warnings_for_sample_size_and_audience():
    df = _offers([("Loyalty Offer", "returning", 300, 20, 20000.0, 1000.0, 21000.0),
                  ("No Offer", "first_time", 9000, 180, 200000.0, 0.0, 200000.0),
                  ("No Offer", "returning", 3000, 120, 150000.0, 0.0, 150000.0)])
    t = offers.offer_table(df)
    w = " ".join(offers.comparability_warnings(t, offers.offer_by_customer_type(df)))
    assert "Sample sizes differ substantially" in w
    assert "only 300 visitors" in w
    assert "only shown to returning customers" in w
    assert "not comparable" in w
    assert "randomized" in offers.CAUSAL_NOTE


def test_offer_zero_visitors_and_missing_discount():
    df = _offers([("Family Package", "first_time", 0, 0, 0.0, None, None)]).drop(columns=["discount_cost", "gross_booking_value"])
    t = offers.offer_table(df)
    assert pd.isna(t.loc[0, "conversion_rate"]) and pd.isna(t.loc[0, "discount_cost"])


def test_travel_offer_file_reconciles_and_loyalty_is_returning_only():
    f = _sim()
    o, c = f[travel_data.TRAVEL_OFFER], f[travel_data.TRAVEL_CAMPAIGN]
    assert o["bookings"].sum() == c["bookings"].sum() and o["visitors"].sum() == c["visitors"].sum()
    assert o["revenue"].sum() == pytest.approx(c["revenue"].sum(), abs=0.05)
    assert set(c.loc[c["offer_type"] == "Loyalty Offer", "customer_type"]) == {"returning"}
