import math

import pandas as pd
import pytest

from src.mi.analytics import kpis
from src.mi.analytics.validation import validate_performance_csv


def frame(rows):
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    return df


BASE = [
    dict(date="2026-01-01", campaign_id="C1", channel="Paid Search", impressions=1000, clicks=50, sessions=40, orders=4, revenue=200.0, spend=100.0),
    dict(date="2026-01-02", campaign_id="C1", channel="Paid Search", impressions=1000, clicks=50, sessions=40, orders=6, revenue=300.0, spend=100.0),
    dict(date="2026-01-01", campaign_id="C2", channel="Email", impressions=500, clicks=25, sessions=20, orders=5, revenue=250.0, spend=10.0),
]


def test_core_kpis_are_exact():
    k = kpis.compute_kpis(frame(BASE))
    assert k["revenue"] == 750.0 and k["spend"] == 210.0 and k["orders"] == 15
    assert k["ctr"] == pytest.approx(125 / 2500)
    assert k["conversion_rate"] == pytest.approx(15 / 100)
    assert k["aov"] == pytest.approx(50.0)
    assert k["cpa"] == pytest.approx(14.0)
    assert k["revenue_to_spend"] == pytest.approx(750 / 210)


def test_roas_only_counts_advertising_channels():
    k = kpis.compute_kpis(frame(BASE))
    assert k["roas_paid"] == pytest.approx(500 / 200)  # Email excluded
    explicit = kpis.compute_kpis(frame(BASE), {"Paid Search", "Email"})
    assert explicit["roas_paid"] == pytest.approx(750 / 210)
    none = kpis.compute_kpis(frame(BASE), set())
    assert none["roas_paid"] is None


@pytest.mark.parametrize("num,den", [(10, 0), (0, 0), (None, 5), (5, None), (float("nan"), 3), ("x", 2)])
def test_safe_div_returns_none_for_unsafe_inputs(num, den):
    assert kpis.safe_div(num, den) is None


def test_zero_denominators_everywhere_do_not_raise():
    zero = frame([dict(date="2026-01-01", campaign_id="Z", channel="Organic", impressions=0, clicks=0, sessions=0, orders=0, revenue=0.0, spend=0.0)])
    k = kpis.compute_kpis(zero)
    for key in ["ctr", "conversion_rate", "aov", "cpa", "revenue_to_spend", "roas_paid", "click_to_session_rate"]:
        assert k[key] is None, key
    assert kpis.by_channel(zero).iloc[0]["ctr"] is None or math.isnan(kpis.by_channel(zero).iloc[0]["ctr"])
    assert kpis.fmt(None, "pct") == "n/a"
    tr = kpis.trend(zero)
    assert len(tr) == 1


def test_empty_frame_is_safe():
    empty = frame(BASE).iloc[0:0]
    k = kpis.compute_kpis(empty)
    assert k["revenue"] == 0.0 and k["ctr"] is None
    assert kpis.trend(empty).empty


def test_no_cac_without_new_customers_column():
    assert kpis.compute_kpis(frame(BASE))["marketing_cost_per_new_customer"] is None
    df = frame(BASE)
    df["new_customers"] = [2, 3, 5]
    k = kpis.compute_kpis(df)
    assert k["marketing_cost_per_new_customer"] == pytest.approx(210 / 10)
    assert "not full CAC" in kpis.LABELS["marketing_cost_per_new_customer"]


def test_by_channel_and_campaign_sorted_by_revenue():
    ch = kpis.by_channel(frame(BASE))
    assert list(ch["channel"]) == ["Paid Search", "Email"]
    camp = kpis.by_campaign(frame(BASE))
    assert set(camp["campaign_id"]) == {"C1", "C2"}
    assert camp.set_index("campaign_id").loc["C1", "channels"] == "Paid Search"


def test_facts_are_traceable_to_dataframe(perf_text):
    df, _ = validate_performance_csv(perf_text)
    facts = kpis.build_facts(df)
    assert facts["overall.revenue"]["value"] == pytest.approx(df["revenue"].sum())
    assert facts["overall.revenue"]["display"] == f"${df['revenue'].sum():,.2f}"
    email_rev = df[df["channel"] == "Email"]["revenue"].sum()
    assert facts["channel.Email.revenue"]["value"] == pytest.approx(email_rev)
    assert facts["channel.Email.roas_paid"]["display"] == "n/a"  # not an advertising channel
    assert "trend.revenue_second_half_vs_first_half" in facts


def test_render_with_facts_substitutes_and_flags_unknown():
    facts = {"overall.revenue": {"display": "$750.00"}}
    text, used, unknown = kpis.render_with_facts("Revenue was {{overall.revenue}} and {{made.up}}.", facts)
    assert text == "Revenue was $750.00 and [unverified]."
    assert used == ["overall.revenue"] and unknown == ["made.up"]


def test_untraced_number_detection():
    assert kpis.find_untraced_numbers("Revenue grew 23% to $1,200 with a 3.4x ratio") == ["23%", "$1,200", "3.4x"]
    assert kpis.find_untraced_numbers("Revenue was {{overall.revenue}}.") == []
    assert kpis.find_untraced_numbers("Run the test for 14 days with 2 variants in 2026") == []
    assert kpis.find_untraced_numbers("About 450 orders") == ["450"]
