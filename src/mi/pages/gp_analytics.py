"""GrowthPilot AI analytics tabs added in v0.2: YoY, customers, offers, response model, brand metrics, analytics
datasets and the fact-grounded AI briefing. All numbers are computed in src/mi/analytics; this module only renders."""

from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from .. import demo_loader
from ..ai import services
from ..ai.client import AIError
from ..ai.sanitize import safe_export_frame
from ..analytics import cohorts, offers, regression, yoy
from ..analytics.bundle import compute_bundle, default_window, pick_campaign_dataset
from ..analytics.datasets import SPECS, validate_dataset
from ..analytics.facts import _fmt
from ..analytics.kpis import render_with_facts
from ..context import AppContext
from ..repositories import MEASUREMENT_PROFILES
from ..ui.charts import COLORS, PALETTE, frame_for, int_config, money_config, pct_config, style
from ..ui.components import (md_safe, ai_badge, ai_unavailable, badge, empty_state, esc, kpi_row, loading_skeleton, note,
                             pick_one, shared_date_range, shared_multiselect, show_warnings, source_badge, takeaway)

BUSINESS_QUESTION = ("Which channels and offers are associated with higher cruise booking conversion among first time "
                     "and returning customers?")



def _money_short(v) -> str:
    """Compact currency for KPI cards ($18.24M); the tables below keep exact values."""
    if v is None or pd.isna(v):
        return "n/a"
    a = abs(float(v))
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div * 10 or (suf != "K" and a >= div):
            return f"{'-' if v < 0 else ''}${a / div:,.2f}{suf}"
    return _fmt(v, "currency")

def _is_demo(ds: dict) -> bool:
    return str(ds.get("source_label", "")).startswith("demo")


def _source_line(ds: dict) -> None:
    st.markdown(f"{source_badge(ds['source_label'])} <span class='mi-sub'>{esc(ds['name'])}, <code>{ds['id']}</code></span>",
                unsafe_allow_html=True)


def _campaign_dataset(ctx: AppContext, key: str) -> tuple[dict | None, pd.DataFrame | None]:
    saved = ctx.repo.list_perf_datasets(ctx.brand["id"])
    if not saved:
        return None, None
    default = pick_campaign_dataset(saved)
    opts = {f"{d['name']} ({d['id']})": d for d in saved}
    labels = list(opts)
    ds = pick_one("Performance dataset", opts, key=key, index=labels.index(f"{default['name']} ({default['id']})"))
    return ds, frame_for(ds)


def _travel_hint(ctx: AppContext, what: str) -> None:
    profile = ctx.brand.get("measurement_profile")
    if profile == "travel":
        empty_state(f"No {what} yet", "Load the travel case in the Data tab (one click), or upload your own file there.")
    else:
        empty_state(f"No {what} for {ctx.brand['name']}",
                    "Upload a file in the Data tab. The cruise case lives in the Harborlight Voyages "
                    "workspace, so it never mixes with this brand's data.")


def _window_inputs(df: pd.DataFrame, key: str, date_col: str = "date") -> tuple[date, date] | None:
    dmin, dmax = df[date_col].min().date(), df[date_col].max().date()
    d0, d1 = default_window(df.rename(columns={date_col: "date"})) if date_col != "date" else default_window(df)
    picked = shared_date_range("Date range", (d0, d1), dmin, dmax, key)
    if not (isinstance(picked, (list, tuple)) and len(picked) == 2):
        st.info("Select both a start and an end date.")
        return None
    return picked[0], picked[1]


_SHARED_DIMS = {"Channel": "channel", "Campaign": "campaign", "Customer type": "customer_type", "Offer type": "offer_type"}


def _multi(col, label: str, values: list[str], key: str) -> list[str]:
    """Filters with the same label share one selection across the views (v0.5.0)."""
    dim = _SHARED_DIMS.get(label)
    if dim is None:
        return col.multiselect(label, values, default=values, key=key)
    return shared_multiselect(col, label, values, key, dim)


# ------------------------------------------------------------------------------ YoY
def tab_yoy(ctx: AppContext) -> None:
    bid = ctx.brand["id"]
    ds, df = _campaign_dataset(ctx, f"yoy_ds_{bid}")
    if ds is None or df is None:
        _travel_hint(ctx, "performance data")
        return
    with st.expander("Filters: dates, channels, campaigns, customers and offers"):
        window = _window_inputs(df, f"yoy_dt_{ds['id']}")
        f1, f2 = st.columns(2)
        f3, f4 = st.columns(2)
        chans = _multi(f1, "Channel", sorted(df["channel"].unique()), f"yoy_ch_{ds['id']}")
        camps = _multi(f2, "Campaign", sorted(df["campaign"].unique()), f"yoy_cp_{ds['id']}")
        ctypes = sorted(df["customer_type"].unique())
        otypes = sorted(df["offer_type"].unique())
        ct = _multi(f3, "Customer type", ctypes, f"yoy_ct_{ds['id']}") if ctypes != ["not recorded"] else None
        ot = _multi(f4, "Offer type", otypes, f"yoy_ot_{ds['id']}") if otypes != ["not recorded"] else None
        if ct is None:
            f3.caption("Customer type: not recorded in this dataset.")
        if ot is None:
            f4.caption("Offer type: not recorded in this dataset.")
    if window is None:
        return
    view = yoy.apply_filters(df, chans, camps, ct, ot)
    if view.empty:
        empty_state("No rows match these filters", "Select at least one value in every filter.")
        return
    try:
        res = yoy.yoy_compare(view, *window)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.session_state[f"ga_window_{bid}"] = window
    c, p, ch = res.current, res.prior, res.changes

    def delta(key: str, kind: str = "signed_pct") -> str | None:
        v = ch.get(key)
        return None if v is None else _fmt(v, kind)

    if p is not None and ch.get("revenue") is not None and ch.get("conversion_rate") is not None:
        why = ""
        if ch["revenue"] > 0 and ch["conversion_rate"] < 0:
            why = " The growth came with a lower conversion rate, so it was not driven by better conversion."
        takeaway(f"Revenue is {'up' if ch['revenue'] >= 0 else 'down'} {abs(ch['revenue']):.1%} on the same dates a year "
                 f"earlier, and conversion changed {ch['conversion_rate']:+.2f} percentage points.{why}")
    kpi_row([
        ("Revenue growth", delta("revenue") or "n/a", "Change versus the prior year window. n/a when there is no prior data."),
        ("Conversion rate change", delta("conversion_rate", "pp") or "n/a", "Percentage points, not percent."),
        ("Revenue", _money_short(c["revenue"]), "Booking revenue net of discounts, selected window. Exact value in the table."),
        ("Bookings", _fmt(c["conversions"], "int"), None),
    ])
    st.caption(f"{res.current_window[0]} to {res.current_window[1]} compared with {res.prior_window[0]} to "
               f"{res.prior_window[1]}.")
    if p is None:
        for n in res.notes:
            (st.warning if res.status in {"no_prior_data", "partial_prior"} and "prior" in n.lower() else st.info)(n)
        empty_state("Nothing to compare yet", "This dataset has no rows in the prior year window. Growth is shown as n/a "
                                              "rather than estimated.")
        return

    table = res.to_table()
    fmt_kind = {"revenue": "currency", "spend": "currency", "conversions": "int", "visitors": "int",
                "conversion_rate": "pct", "avg_booking_value": "currency"}
    show = pd.DataFrame({
        "Metric": table["metric"],
        "Selected window": [_fmt(v, fmt_kind[k]) for k, v in zip(table["key"], table["current"])],
        "Prior year window": [_fmt(v, fmt_kind[k]) for k, v in zip(table["key"], table["prior"])],
        "Change": [_fmt(v, "pp") if k == "conversion_rate" else _fmt(v, "signed_pct") for k, v in zip(table["key"], table["change"])],
    })
    m = yoy.monthly_series(view, *window)
    fig = go.Figure()
    for i, (label, g) in enumerate(m.groupby("series", sort=False)):
        fig.add_bar(name=label, x=g["month"], y=g["revenue"], marker_color=COLORS[0] if i == 0 else COLORS[7])
    fig.update_layout(barmode="group", title="Is revenue ahead of last year, month by month?", yaxis_title="USD")
    st.plotly_chart(style(fig), width="stretch")

    with st.expander("Details: full comparison table, conversion by month, channels and notes"):
        _source_line(ds)
        kpi_row([("Spend", _money_short(c["spend"]), "Exact value in the table."),
                 ("Conversion rate", _fmt(c["conversion_rate"], "pct"), "Bookings / visitors."),
                 ("Average booking value", _fmt(c["avg_booking_value"], "currency"), "Revenue / bookings.")])
        for n in res.notes:
            (st.warning if res.status in {"no_prior_data", "partial_prior"} and "prior" in n.lower() else st.info)(n)
        st.dataframe(show, hide_index=True, width="stretch")
        if res.current_days != res.prior_days:
            st.caption(md_safe(f"Revenue per day: {_fmt(c.get('revenue_per_day'), 'currency')} vs "
                               f"{_fmt(p.get('revenue_per_day'), 'currency')} ({_fmt(ch.get('revenue_per_day'), 'signed_pct')})."))
        fig = go.Figure()
        for i, (label, g) in enumerate(m.groupby("series", sort=False)):
            fig.add_scatter(name=label, x=g["month"], y=g["conversion_rate"] * 100, mode="lines+markers",
                            line=dict(color=COLORS[0] if i == 0 else COLORS[7], dash="solid" if i == 0 else "dot"))
        fig.update_layout(title="Is conversion keeping pace?", yaxis_title="Conversion rate (%)")
        st.plotly_chart(style(fig), width="stretch")
        st.markdown("#### By channel")
        by = yoy.yoy_by(view, *window, "channel")
        st.dataframe(by, hide_index=True, width="stretch", column_config={
            "channel": "Channel", "revenue": money_config("Revenue"), "revenue_prior": money_config("Revenue (prior)"),
            "revenue_growth": pct_config("Revenue growth"), "conversions": int_config("Bookings"),
            "conversions_prior": int_config("Bookings (prior)"), "conversion_rate": pct_config("Conv. rate"),
            "conversion_rate_prior": pct_config("Conv. rate (prior)"),
            "conversion_rate_pp": st.column_config.NumberColumn("Conv. change (pp)", format="%+.2f"),
            "spend": money_config("Spend"), "spend_prior": money_config("Spend (prior)")})
        st.download_button("Download YoY table (CSV)", safe_export_frame(by).to_csv(index=False),
                           file_name="yoy_by_channel.csv", mime="text/csv", key=f"dl_yoy_{bid}")


# ------------------------------------------------------------------------ Customers
def tab_customers(ctx: AppContext) -> None:
    bid, repo = ctx.brand["id"], ctx.repo
    ds = repo.latest_analytics_dataset(bid, "cohort")
    if ds is None:
        _travel_hint(ctx, "customer cohort data")
        return
    bk = frame_for(ds)
    if bk is None:
        st.error("The saved cohort dataset no longer validates.")
        return
    with st.expander("Filters: dates, channels and offers"):
        window = _window_inputs(bk, f"co_dt_{ds['id']}", "booking_date")
        f1, f2 = st.columns(2)
        chans = _multi(f1, "Channel", sorted(bk["channel"].unique()), f"co_ch_{ds['id']}")
        offs = _multi(f2, "Offer type", sorted(bk["offer_type"].unique()), f"co_of_{ds['id']}")
    if window is None:
        return
    view = bk[bk["channel"].isin(chans) & bk["offer_type"].isin(offs)]
    camp_ds = pick_campaign_dataset(repo.list_perf_datasets(bid))
    den, camp = None, None
    if camp_ds is not None:
        camp = frame_for(camp_ds)
        if camp is not None and "customer_type" in camp:
            den = cohorts.visitor_denominators(yoy.apply_filters(camp, chans, None, None, offs), *window)
    table, checks = cohorts.cohort_summary(view, *window, den)
    if checks["bookings_total"] == 0:
        empty_state("No bookings in this selection", "Widen the dates or select more channels and offers.")
        return
    rows = {r["customer_class"]: r for _, r in table.iterrows()}
    if {"first_time", "returning"} <= set(rows) and all(rows[k]["conversion_rate"] is not None for k in rows):
        ft, rt = rows["first_time"], rows["returning"]
        takeaway(f"Returning customers convert at {_fmt(rt['conversion_rate'], 'pct')}, first time customers at "
                 f"{_fmt(ft['conversion_rate'], 'pct')}. First time customers still bring "
                 f"{_fmt(ft['revenue_share'], 'pct')} of revenue.")
    cols = st.columns(len(rows) or 1)
    for col, (_, r) in zip(cols, table.iterrows()):
        with col:
            st.markdown(f"#### {esc(r['label'])}")
            st.metric("Revenue contribution", _fmt(r["revenue_share"], "pct"), help="Share of revenue in the selection.")
            st.metric("Conversion rate", _fmt(r["conversion_rate"], "pct") if r["conversion_rate"] is not None else "n/a",
                      help="Booking level bookings / visitors of this customer type, from the campaign file. n/a when no "
                           "valid denominator exists.")
    ok = checks["no_double_counting"]
    st.markdown(badge("approved" if ok else "warn", "No double counting" if ok else "Counts do not reconcile"),
                unsafe_allow_html=True)
    with st.expander("Details: customers, bookings, revenue, charts and acquisition cost"):
        _source_line(ds)
        st.caption("Each customer is counted once per window: first time if their first ever booking falls inside the "
                   "window, returning if it was earlier. All their bookings in the window go to that one class.")
        for _, r in table.iterrows():
            st.markdown(f"**{r['label']}**")
            kpi_row([("Customers", _fmt(r["customers"], "int"), "Unique customers in this class."),
                     ("Bookings", _fmt(r["bookings"], "int"), None),
                     ("Revenue", _money_short(r["revenue"]), None),
                     ("Average booking value", _fmt(r["avg_booking_value"], "currency"), None),
                     ("Bookings per customer", _fmt(r["bookings_per_customer"], "number"), None)])
        _customer_details(ctx, view, table, checks, window, den, camp_ds, camp, chans, offs, ds)


def _customer_details(ctx, view, table, checks, window, den, camp_ds, camp, chans, offs, ds) -> None:
    st.caption(f"Check: {checks['unique_customers']:,} unique customers = {checks['customers_sum']:,} across classes; "
               f"{checks['bookings_total']:,} bookings = {checks['bookings_sum']:,}; revenue reconciles to the cent. "
               + (f"{checks.get('repeat_bookings_by_first_time_customers', 0):,} repeat booking(s) by first time customers "
                  "stay in the first time class." if "repeat_bookings_by_first_time_customers" in checks else ""))
    if den is None:
        st.info("Conversion rate is not shown: no campaign-performance dataset with a customer_type column supplies "
                "visitors for this brand, so there is no valid denominator.")
    c1, c2 = st.columns(2)
    with c1:
        fig = go.Figure(go.Bar(x=table["label"], y=table["revenue_share"] * 100, marker_color=[COLORS[0], COLORS[2]],
                               text=[_fmt(v, "pct") for v in table["revenue_share"]], textposition="outside"))
        fig.update_layout(title="Who brings in the revenue?", yaxis_title="Share of revenue (%)")
        st.plotly_chart(style(fig), width="stretch")
    with c2:
        if table["conversion_rate"].notna().all():
            fig = go.Figure(go.Bar(x=table["label"], y=table["conversion_rate"] * 100, marker_color=[COLORS[0], COLORS[2]]))
            fig.update_layout(title="Who converts once they visit?", yaxis_title="Conversion rate (%)")
        else:
            fig = go.Figure(go.Bar(x=table["label"], y=table["avg_booking_value"], marker_color=[COLORS[0], COLORS[2]]))
            fig.update_layout(title="Average booking value by class", yaxis_title="USD")
        st.plotly_chart(style(fig), width="stretch")
    if camp_ds is not None and camp is not None and "new_customers" in camp:
        st.markdown("#### Acquisition cost (CAC) by channel")
        blended = cohorts.acquisition_cost(yoy.apply_filters(camp, chans, None, None, offs), *window)
        cac_t = cohorts.acquisition_cost_by(yoy.apply_filters(camp, chans, None, None, offs), *window)
        if blended["blended_cost_per_new_customer"] is not None:
            st.metric("Blended CAC (all spend / new customers)", _fmt(blended["blended_cost_per_new_customer"], "currency"),
                      help=blended["note"])
        st.dataframe(cac_t, hide_index=True, width="stretch", column_config={
            "channel": "Channel", "spend": money_config("Spend"),
            "new_customers": st.column_config.NumberColumn("New customers", format="%.0f"),
            "bookings": st.column_config.NumberColumn("Bookings", format="%.0f"),
            "cac": money_config("CAC (spend / attributed new customers)"),
            "share_of_new_customers": st.column_config.NumberColumn("Share of new customers", format="percent")})
        st.caption("Channel CAC uses new customers as attributed in the campaign file (last touch). "
                   "It describes cost per attributed new customer; it is not the causal cost of acquiring one, and "
                   "owned channels with no spend show no CAC.")
    st.markdown("#### By channel of booking")
    st.caption("A customer who booked through two channels appears in both rows, so channel customer counts do not "
               "add up to the total.")
    st.dataframe(cohorts.cohort_by(view, *window, "channel"), hide_index=True, width="stretch",
                 column_config={"revenue": money_config("Revenue"), "avg_booking_value": money_config("Avg booking value")})


# --------------------------------------------------------------------------- Offers
def tab_offers(ctx: AppContext) -> None:
    bid = ctx.brand["id"]
    ds = ctx.repo.latest_analytics_dataset(bid, "offer")
    if ds is None:
        _travel_hint(ctx, "offer data")
        return
    df = frame_for(ds)
    if df is None:
        st.error("The saved offer dataset no longer validates.")
        return
    months = sorted(df["month"].dt.strftime("%Y-%m").unique())
    m0 = next((m for m in months if m.endswith("-01") and m[:4] == months[-1][:4]), months[0])
    with st.expander("Filters: months and customer type"):
        f1, f2 = st.columns(2)
        rng = f1.select_slider("Months", options=months, value=(m0, months[-1]), key=f"of_m_{ds['id']}")
        ctypes = _multi(f2, "Customer type", sorted(df["customer_type"].unique()), f"of_ct_{ds['id']}")
    ms = df["month"].dt.strftime("%Y-%m")
    view = df[(ms >= rng[0]) & (ms <= rng[1]) & df["customer_type"].isin(ctypes)]
    if view.empty:
        empty_state("No rows match these filters", "Widen the months or select a customer type.")
        return
    table = offers.offer_table(view)
    by_type = offers.offer_by_customer_type(view)
    warns = offers.comparability_warnings(table, by_type)
    takeaway("Offers are shown to different people, so a higher rate is an association, not proof the offer works."
             + (f" Read the {len(warns)} fairness warnings before comparing." if warns else ""))
    fig = go.Figure(go.Bar(x=table["offer_type"], y=table["conversion_rate"] * 100, marker_color=COLORS[1],
                           error_y=dict(type="data", symmetric=False,
                                        array=(table["cr_high"] - table["conversion_rate"]) * 100,
                                        arrayminus=(table["conversion_rate"] - table["cr_low"]) * 100)))
    fig.update_layout(title="Conversion rate by offer (with 95% interval)", yaxis_title="Conversion rate (%)")
    st.plotly_chart(style(fig), width="stretch")
    if warns:
        with st.expander(f"Why these comparisons are not fair ({len(warns)} warnings)"):
            show_warnings(warns)
    with st.expander("Details: offer table, value and discount, and comparisons within one customer type"):
        _offer_details(ds, table, by_type)


def _offer_details(ds: dict, table: pd.DataFrame, by_type: pd.DataFrame) -> None:
    _source_line(ds)
    st.caption(offers.CAUSAL_NOTE)
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "offer_type": "Offer", "visitors": int_config("Visitors"), "bookings": int_config("Bookings"),
        "conversion_rate": pct_config("Conv. rate"), "cr_low": pct_config("95% low"), "cr_high": pct_config("95% high"),
        "revenue": money_config("Revenue"), "avg_booking_value": money_config("Avg booking value"),
        "discount_cost": money_config("Discount cost"), "discount_per_booking": money_config("Discount / booking"),
        "discount_pct_of_gross": pct_config("Discount % of gross"),
        "returning_share_of_visitors": pct_config("Returning share")})
    with st.container():
        fig = go.Figure()
        fig.add_bar(name="Average booking value", x=table["offer_type"], y=table["avg_booking_value"], marker_color=COLORS[0])
        if table["discount_per_booking"].notna().any():
            fig.add_bar(name="Discount cost per booking", x=table["offer_type"], y=table["discount_per_booking"],
                        marker_color=COLORS[3])
        fig.update_layout(barmode="group", title="What does each booking bring in, and cost in discount?", yaxis_title="USD")
        st.plotly_chart(style(fig), width="stretch")
    st.markdown("#### Within the same customer type")
    st.caption("Comparing offers inside one customer type removes one source of audience difference. Others remain "
               "(channel, season, eligibility).")
    st.dataframe(by_type, hide_index=True, width="stretch", column_config={
        "offer_type": "Offer", "customer_type": "Customer type", "visitors": int_config("Visitors"), "bookings": int_config("Bookings"), "conversion_rate": pct_config("Conv. rate"),
        "avg_booking_value": money_config("Avg booking value")})


# ------------------------------------------------------------------- Response model
def tab_model(ctx: AppContext) -> None:
    bid = ctx.brand["id"]
    st.markdown(badge("warn", "Exploratory, not a validated marketing mix model"), unsafe_allow_html=True)
    st.caption("Linear regression of weekly bookings on channel spend, planned promotions, holidays, trend and seasonality. "
               "Coefficients are associations, not proof of incremental advertising impact.")
    ds, df = _campaign_dataset(ctx, f"rm_ds_{bid}")
    if ds is None or df is None:
        _travel_hint(ctx, "performance data")
        return
    table, labels = regression.build_weekly(df)
    allowed = regression.allowed_features(table)
    if len(table) < 30:
        empty_state("Not enough history", f"This dataset has {len(table)} complete week(s). A response model needs at least "
                                          "30 weeks so the holdout weeks are meaningful.")
        return
    outcome = st.radio("Outcome", ["bookings", "revenue"], key=f"rm_out_{ds['id']}", horizontal=True,
                       format_func=lambda o: "Weekly bookings" if o == "bookings" else "Weekly revenue")
    feats = st.multiselect("Inputs", allowed, default=allowed, format_func=lambda f: labels.get(f, f),
                           key=f"rm_ft_{ds['id']}")
    try:
        rep = regression.run_model(table, feats, outcome, labels=labels)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.session_state[f"ga_model_{bid}"] = rep
    show_warnings(rep.warnings)
    sn = rep.baselines.get("seasonal_naive")
    kpi_row([
        ("Holdout error (MAPE)", _fmt(rep.test_metrics["mape"], "pct"), f"Mean absolute % error on the last {rep.n_test} weeks, "
                                                                          "which the model never saw."),
        ("Holdout R squared", _fmt(rep.test_metrics["r2"], "number"), None),
        ("Baseline: same week last year", _fmt(sn["mape"], "pct") if sn else "n/a", "MAPE of a seasonal naive forecast."),
        ("Training weeks", f"{rep.n_train}", f"{rep.train_period[0]} to {rep.train_period[1]}; holdout {rep.test_period[0]} "
                                             f"to {rep.test_period[1]}."),
    ])
    pr = rep.predictions
    fig = go.Figure()
    fig.add_scatter(x=pr["week_start"], y=pr["actual"], name="Actual", mode="lines", line=dict(color=COLORS[0]))
    for s, color in (("train", COLORS[2]), ("test", COLORS[1])):
        part = pr[pr["set"] == s]
        fig.add_scatter(x=part["week_start"], y=part["predicted"], name=f"Predicted ({'training' if s == 'train' else 'holdout'})",
                        mode="lines", line=dict(color=color, dash="dot"))
    fig.add_vline(x=pr.loc[pr["set"] == "test", "week_start"].iloc[0], line_dash="dash", line_color=PALETTE["muted"])
    fig.update_layout(title="Does the model track weeks it has not seen?", yaxis_title=f"Weekly {outcome}")
    st.plotly_chart(style(fig, 360), width="stretch")
    st.caption("Dashed line: start of the chronological holdout. Everything to its right was predicted without being used for fitting.")
    with st.expander("Model details: coefficients, diagnostics, backtest and limitations"):
        _model_details(rep, labels, outcome, pr, ds)


def _model_details(rep, labels: dict, outcome: str, pr: pd.DataFrame, ds: dict) -> None:
    _source_line(ds)
    st.markdown("**Inputs that are blocked, and why**")
    for f, why in regression.BLOCKED_FEATURES.items():
        st.markdown(f"- **{f}**: {why}")
    st.markdown("#### Coefficients (associations, conditional on the other inputs)")
    st.dataframe(rep.coefficients, hide_index=True, width="stretch", column_config={
        "input": None, "label": "Input", "coefficient": st.column_config.NumberColumn("Coefficient", format="%.3f"),
        "std_error_hac": st.column_config.NumberColumn("Std. error (HAC)", format="%.3f"),
        "ci_low": st.column_config.NumberColumn("95% low", format="%.3f"),
        "ci_high": st.column_config.NumberColumn("95% high", format="%.3f"),
        "p_value_approx": st.column_config.NumberColumn("p (approx.)", format="%.4f"),
        "standardized": st.column_config.NumberColumn("Standardized", format="%.2f")})
    st.caption("Spend inputs are in $000s per week: a coefficient of 2.0 means weeks with $1,000 more spend in that channel "
               "had about 2 more " + outcome + ", holding the other inputs fixed. That is an association in this data, not "
               "the return you would get from adding budget.")
    d1, d2 = st.columns(2)
    res_ = rep.diagnostics["train_residuals"]
    with d1:
        fig = go.Figure(go.Scatter(x=rep.diagnostics["train_fitted"], y=res_, mode="markers", marker=dict(color=COLORS[6], size=6)))
        fig.add_hline(y=0, line_dash="dot", line_color=PALETTE["muted"])
        fig.update_layout(title="Residuals vs fitted (look for patterns)", xaxis_title="Fitted", yaxis_title="Residual")
        st.plotly_chart(style(fig), width="stretch")
    with d2:
        tr = pr[pr["set"] == "train"]
        fig = go.Figure(go.Bar(x=tr["week_start"], y=res_, marker_color=COLORS[6]))
        fig.update_layout(title="Residuals over time (look for runs)", yaxis_title="Residual")
        st.plotly_chart(style(fig), width="stretch")
    dw = rep.diagnostics["durbin_watson"]
    vif = pd.DataFrame([{"Input": labels.get(k, k), "VIF": v} for k, v in rep.diagnostics["vif"].items()])
    e1, e2 = st.columns(2)
    e1.metric("Durbin-Watson", _fmt(dw, "number"), help="About 2 means no autocorrelation; below 1.5 or above 2.5 is a warning.")
    e1.metric("Adjusted R squared (training)", _fmt(rep.diagnostics["adj_r2"], "number"))
    e2.dataframe(vif, hide_index=True, width="stretch", column_config={"VIF": st.column_config.NumberColumn(format="%.1f")})
    if not rep.backtest.empty:
        st.markdown("#### Expanding window backtest")
        st.dataframe(rep.backtest, hide_index=True, width="stretch", column_config={
            "mae": st.column_config.NumberColumn("MAE", format="%.1f"), "rmse": st.column_config.NumberColumn("RMSE", format="%.1f"),
            "mape": pct_config("MAPE"), "r2": st.column_config.NumberColumn("R squared", format="%.2f")})
    st.markdown("#### Limitations")
    for lim in rep.limitations:
        st.markdown(f"- {lim}")


def data_section(ctx: AppContext) -> None:
    bid, repo, brand = ctx.brand["id"], ctx.repo, ctx.brand
    st.markdown("### Analytics datasets")
    note("Journey, cohort, offer, experiment and brand-metric files. Each is validated, labelled by source and kept "
         "inside this brand's workspace.")
    if brand.get("measurement_profile") == "travel":
        if st.button("Load the travel case (all five datasets, research and experiment plans)", type="primary",
                     key=f"travel_load_{bid}"):
            with loading_skeleton("Loading the travel datasets", blocks=1):
                created = demo_loader.load_travel_demo(repo, bid)
            st.success(f"Loaded {len(created)} item(s)." if created
                       else "The travel case is already loaded.")
    kind = st.selectbox("File type", list(SPECS), format_func=lambda k: SPECS[k].label, key=f"ad_kind_{bid}")
    st.caption("Required columns: " + ", ".join(SPECS[kind].required))
    up = st.file_uploader("Upload CSV", type=["csv"], key=f"ad_up_{bid}_{kind}")
    if up is not None:
        text = up.getvalue().decode("utf-8-sig", errors="replace")
        clean, rep = validate_dataset(kind, text)
        c1, c2, c3 = st.columns(3)
        c1.metric("Rows in file", f"{rep.rows_in:,}")
        c2.metric("Rows used", f"{rep.rows_used:,}")
        c3.metric("Rows excluded", f"{rep.rows_excluded:,}")
        for e in rep.errors:
            st.error(e)
        for w in rep.warnings:
            st.warning(w)
        for i in rep.info:
            st.caption(i)
        if rep.is_usable:
            name = st.text_input("Dataset name", value=up.name, key=f"ad_nm_{bid}_{kind}")
            if st.button("Save dataset", key=f"ad_save_{bid}_{kind}"):
                did = repo.add_analytics_dataset(bid, kind, name.strip() or up.name, "user_upload", text, rep.to_dict(),
                                                 rep.rows_used)
                st.success(f"Saved as {did}.")
    saved = repo.list_analytics_datasets(bid)
    if saved:
        st.markdown("#### Saved analytics datasets")
        for d in saved:
            st.markdown(f"{source_badge(d['source_label'])} **{esc(SPECS[d['kind']].label if d['kind'] in SPECS else 'Session clickstream')}**: {esc(d['name'])}, "
                        f"{d['row_count']:,} rows, <code>{d['id']}</code>", unsafe_allow_html=True)


# --------------------------------------------------------------------- AI briefing
@st.cache_data(show_spinner=False, max_entries=8, ttl=600)
def _bundle_facts(_repo, brand_id: str, window: tuple | None, stamp: tuple) -> tuple[dict, list[str], list[str]]:
    b = compute_bundle(_repo, brand_id, window)
    return b.facts(), b.data_labels, b.notes


def _stamp(repo, brand_id: str) -> tuple:
    """Changes whenever the brand's data changes, so cached facts are rebuilt."""
    return (tuple(d["id"] for d in repo.list_perf_datasets(brand_id)),
            tuple(d["id"] for d in repo.list_analytics_datasets(brand_id)),
            tuple((r["id"], r["decision"]) for r in repo.list_experiment_results(brand_id)))


def briefing_section(ctx: AppContext) -> None:
    repo, brand, ai = ctx.repo, ctx.brand, ctx.ai
    bid = brand["id"]
    window = st.session_state.get(f"ga_window_{bid}")
    with loading_skeleton("Calculating verified facts", blocks=1):
        facts, labels, notes_ = _bundle_facts(repo, bid, window, _stamp(repo, bid))
    if not facts:
        empty_state("No analytics facts yet", "Load analytics datasets in the Data tab first.")
        return
    st.markdown(f"Scope: **{len(facts)} verified facts** from " + ", ".join(esc(x) for x in labels) +
                (f"; window {window[0]} to {window[1]} (from the Year over year tab)." if window else "."),
                unsafe_allow_html=True)
    for n_ in notes_:
        st.caption(n_)
    with st.expander("Verified facts the analyst may cite"):
        st.dataframe(pd.DataFrame([{"Fact ID": k, "Metric": v["label"], "Value": v["display"]} for k, v in facts.items()]),
                     hide_index=True, width="stretch")
    default_q = BUSINESS_QUESTION if brand.get("measurement_profile") == "travel" else brand.get("objectives", "")
    question = st.text_input("Business question", value=default_q, key=f"gp_bq_{bid}")
    if st.button("Generate briefing", type="primary", disabled=ai_unavailable(ai), key=f"gp_brief_{bid}"):
        with loading_skeleton("Writing a briefing from verified facts", blocks=2):
            try:
                res = services.brief_analytics(ai, brand, facts, labels, question)
            except (AIError, ValueError) as exc:
                st.error(str(exc))
            else:
                st.session_state[f"gp_briefing_{bid}"] = {"briefing": res.data, "validation": res.extra["validation"],
                                                         "source": res.source, "warnings": res.warnings, "facts": facts,
                                                         "scope": {"window": [str(w) for w in window] if window else None,
                                                                   "question": question, "data_labels": labels},
                                                         "saved_id": None}
    result = st.session_state.get(f"gp_briefing_{bid}")
    if not result:
        return
    st.markdown("---")
    st.markdown(ai_badge(result["source"]) + (badge("approved", f"Saved as {result['saved_id']}") if result["saved_id"]
                                              else badge("warn", "Not saved yet")), unsafe_allow_html=True)
    show_warnings(result["warnings"])
    f = result["facts"]
    b = result["briefing"]
    picks: list[str] = []
    titles = {"key_observations": "Key observations", "potential_explanations": "Potential explanations (hypotheses)",
              "business_implications": "Business implications", "recommended_investigations": "Recommended investigations"}
    for sec, title in titles.items():
        st.markdown(f"#### {title}")
        if not b[sec]:
            st.caption("None accepted.")
        for i, item in enumerate(b[sec]):
            text = render_with_facts(item["text"], f)[0]
            if st.checkbox(md_safe(text), key=f"brf_pick_{bid}_{sec}_{i}", value=False):
                picks.append(text)
            if item["fact_ids"]:
                st.caption("Facts: " + ", ".join(item["fact_ids"]))
    st.markdown("#### Proposed experiments")
    for pe in b["proposed_experiments"]:
        design = "randomized A/B" if pe["design"] == "randomized_ab" else "observational"
        st.markdown(f"- **{md_safe(esc(render_with_facts(pe['hypothesis'], f)[0]))}**, metric: {esc(pe['primary_metric'])}, "
                    f"design: {design}", unsafe_allow_html=True)
    st.markdown("#### Limitations")
    for lim in b["limitations"]:
        st.markdown(f"- {esc(lim)}", unsafe_allow_html=True)
    rej = result["validation"]["rejected"]
    if rej:
        with st.expander(f"Rejected statements ({len(rej)}): not shown above and cannot be saved"):
            for r in rej:
                st.markdown(f"- [{esc(r['section'])}] {esc(r['text'])}: *{esc(r['reason'])}*", unsafe_allow_html=True)
    st.markdown("#### Human review")
    note("Tick the statements you have checked and agree with. Only ticked statements become learnings. "
         "Edit them afterwards in your own words if needed.")
    edited = st.text_area("Your reviewed learning (optional extra note)", key=f"brf_note_{bid}", height=70)
    if st.button("Save briefing and reviewed learnings", key=f"brf_save_{bid}", disabled=bool(result["saved_id"])):
        if not picks and not edited.strip():
            st.error("Tick at least one statement or write a learning: nothing is saved without human review.")
        else:
            brf = repo.save_briefing(bid, result["scope"], f, b, result["validation"], result["source"])
            for text in picks + ([edited.strip()] if edited.strip() else []):
                repo.add_learning(bid, ("[Reviewed from rule-based briefing] " if result["source"] == "demo" else
                                        "[Reviewed from AI briefing] ") + text, briefing_id=brf)
            result["saved_id"] = brf
            st.success(f"Saved briefing {brf} and {len(picks) + bool(edited.strip())} reviewed learning(s).")
