"""Decision Lab: revenue impact simulator, forecasting, educational MMM, budget optimizer, period drivers,
funnel opportunities, customers and offers, and reviewed AI recommendations. Python calculates every number."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ..analytics import forecasting, mmm as mmm_mod, optimizer, periods, scenarios
from ..analytics.facts import _fmt
from ..analytics.kpis import render_with_facts
from ..context import AppContext, go as nav
from ..repositories import RECO_STATUSES
from ..ui.charts import COLORS, PALETTE, style
from ..ui.theme import CHART_BAND
from ..ui.components import loading_skeleton, md_safe, ai_badge, badge, empty_state, esc, kpi_row, note, page_header, show_warnings, takeaway
from . import decision_common as dc

STEP_LABELS = {"browse_itineraries": "Landing to Browse", "compare_cabins": "Browse to Compare cabins",
               "review_offer": "Compare to Review offer", "start_booking": "Review offer to Start booking",
               "complete_booking": "Start to Complete booking"}


def render(ctx: AppContext) -> None:
    page_header('Forecast and budget', 'What is likely to happen next, and which budget split is worth testing?')
    if ctx.brand is None:
        empty_state("Data is loading", "Reload the page in a moment.")
        return
    if not ctx.repo.list_perf_datasets(ctx.brand["id"]):
        empty_state("No performance data yet", "Load data in Channel performance > More tools > Data, or load the travel case.",
                    "Open channel performance", lambda: nav("GrowthPilot AI"), key="dl_empty")
        return
    pack = dc.get_pack(ctx)
    tabs = st.tabs(["Forecast", "Budget scenarios", "Revenue impact", "More analysis"])
    with tabs[0]:
        _forecast(ctx, pack)
    with tabs[1]:
        _optimizer(ctx, pack)
        with st.expander("The model behind the budget: response curves (MMM)"):
            _mmm(ctx, pack)
    with tabs[2]:
        _revenue_impact(ctx, pack)
    with tabs[3]:
        more = {"Periods and drivers (YoY, MoM, WoW)": _periods, "Funnel opportunities": _funnel,
                "Customers and offers": _customers_offers}
        pick = st.radio("Show", list(more), horizontal=True, key="dl_more")
        more[pick](ctx, pack)


# ------------------------------------------------------------------ revenue impact simulator
def _revenue_impact(ctx: AppContext, pack) -> None:
    base = pack.baseline
    if base is None:
        empty_state("Needs funnel and campaign data", "The simulator starts from the observed funnel (journey dataset) "
                                                      "and campaign totals for the same window.")
        return
    bid = ctx.brand["id"]
    top = st.container()
    with st.expander("Change the levers (default: +1 pp booking completion)"):
        st.caption("Each lever applies only to its eligible population, levers are applied in sequence so nothing is "
                   "counted twice, and percentage points are kept separate from percent.")
        mode = st.radio("Conversion lever", ["Funnel steps", "Overall conversion"], horizontal=True, key=f"ri_mode_{bid}",
                        help="Overall conversion and step levers describe the same thing, so only one can be used.")
        step_pp, overall, ret = {}, 0.0, 0.0
        if mode == "Funnel steps":
            cols = st.columns(3)
            for i, k in enumerate(scenarios.STEP_KEYS):
                step_pp[k] = cols[i % 3].slider(f"{STEP_LABELS[k]} (pp)", -3.0, 3.0, 1.0 if k == "complete_booking" else 0.0,
                                                0.25, key=f"ri_{k}_{bid}",
                                                help="Percentage point change in this step's conversion rate.")
            ret = st.slider("Returning-customer conversion, all steps (pp)", -2.0, 2.0, 0.0, 0.25, key=f"ri_ret_{bid}")
        else:
            overall = st.slider("Overall booking conversion (pp)", -0.5, 0.5, 0.1, 0.05, key=f"ri_ov_{bid}",
                                help="Change in bookings / landing visitors, in percentage points.")
        c1, c2, c3 = st.columns(3)
        spend = c1.slider("Ad spend (%)", -30, 30, 0, 5, key=f"ri_sp_{bid}",
                          help="Uses the MMM response curve when available, otherwise assumes no change in traffic.")
        abv = c2.slider("Average booking value (%)", -10.0, 10.0, 0.0, 0.5, key=f"ri_abv_{bid}")
        disc = c3.slider("Discount depth (pp of gross)", -3.0, 3.0, 0.0, 0.5, key=f"ri_disc_{bid}",
                         help="Change in discount as a share of gross value on discounted bookings.")
        c4, c5 = st.columns(2)
        elast = c4.number_input("Booking response to +1 pp discount (%)", 0.0, 10.0, 0.0, 0.5, key=f"ri_el_{bid}",
                                help="Assumption. Zero means discount changes only change cost, not volume.")
        margin = c5.slider("Contribution margin (assumption)", 0.05, 0.6, 0.30, 0.05, key=f"ri_m_{bid}",
                           help="Share of net revenue kept after variable costs. Not in the data; an assumption.")
        cost = st.number_input("One-off initiative cost for break even ($)", 0, 5_000_000, 50_000, 5_000, key=f"ri_cost_{bid}")
    lv = scenarios.Levers(step_pp=step_pp, overall_conversion_pp=overall, returning_conversion_pp=ret, ad_spend_pct=spend,
                          abv_pct=abv, discount_rate_pp=disc, discount_elasticity=elast)
    resp = scenarios.mmm_spend_response_fn(pack.mmm) if (pack.mmm is not None and pack.mmm.gate["passed"]) else None
    try:
        p = scenarios.project(base, lv, margin=margin, mmm_spend_response=resp)
    except ValueError as exc:
        st.error(str(exc))
        return
    inc = p.incremental
    with top:
        takeaway(f"Projection with the levers below: {inc['bookings']:+,.0f} bookings and "
                 f"{dc.money_short(inc['net_revenue'])} net revenue over the window.")
        st.markdown(dc.label("observed") + " baseline, " + dc.label("assumption") + " levers, " + dc.label("projected")
                    + " results", unsafe_allow_html=True)
        kpi_row([("Incremental bookings", f"{inc['bookings']:+,.0f}", "Projected minus observed baseline."),
                 ("Incremental net revenue", dc.money_short(inc["net_revenue"]), "Net of discounts."),
                 ("Incremental spend", dc.money_short(inc["spend"]), None),
                 ("Incremental contribution", dc.money_short(inc["contribution"]),
                  f"Net revenue x {margin:.0%} margin (assumption) minus extra spend.")])
        _impact_chart(p, inc)
    with st.expander("Details: scenarios, break even, eligible populations and sensitivity"):
        _impact_details(ctx, pack, base, p, inc, lv, margin, resp, cost)


def _impact_chart(p, inc) -> None:
    wf = p.waterfall
    if len(wf):
        fig = go.Figure(go.Waterfall(
            x=list(wf["lever"]) + ["Total"], measure=["relative"] * len(wf) + ["total"],
            y=list(wf["net_revenue"]) + [inc["net_revenue"]],
            text=[dc.money_short(v) for v in list(wf["net_revenue"]) + [inc["net_revenue"]]], textposition="outside",
            increasing={"marker": {"color": COLORS[0]}}, decreasing={"marker": {"color": COLORS[3]}},
            totals={"marker": {"color": COLORS[1]}}))
        fig.update_layout(title="Projected net revenue change by lever (sequential, sums to total)", yaxis_title="USD")
        st.plotly_chart(style(fig, 340), width="stretch")


def _impact_details(ctx, pack, base, p, inc, lv, margin, resp, cost) -> None:
    if inc.get("discount_cost") is not None:
        st.caption(md_safe(f"Discount cost change: {dc.money(inc['discount_cost'])}. Conversion rate change: "
                   f"{inc['conversion_rate']:+.3f} pp. Window: {pack.bundle.window[0]} to {pack.bundle.window[1]}."))
    show_warnings(p.warnings)
    sc = scenarios.scenario_set(base, lv, margin, resp)
    st.markdown("#### Conservative, expected and optimistic")
    st.dataframe(sc, hide_index=True, width="stretch", column_config={
        "lever_scale": st.column_config.NumberColumn("Lever scale", format="%.1fx",
                                                     help="Every lever multiplied by this factor."),
        "incremental_bookings": st.column_config.NumberColumn("Bookings", format="%+.0f"),
        "incremental_net_revenue": st.column_config.NumberColumn("Net revenue", format="$%.0f"),
        "incremental_spend": st.column_config.NumberColumn("Spend", format="$%.0f"),
        "incremental_contribution": st.column_config.NumberColumn("Contribution", format="$%.0f")})
    be = scenarios.break_even(base, "complete_booking", float(cost), margin)
    if be["required_pp"] is not None:
        st.info(md_safe(f"Break even: booking completion would need to rise by {be['required_pp']:.2f} pp over this window for "
                f"contribution to cover a {dc.money(cost)} cost (each +1 pp adds {dc.money(be['contribution_per_pp'])} "
                f"contribution at a {margin:.0%} margin)."))
    st.markdown("#### Eligible populations and sensitivity")
    st.dataframe(p.eligible, hide_index=True, width="stretch", column_config={
        "eligible": st.column_config.NumberColumn("Eligible visitors", format="%.0f"),
        "current_step_conversion": st.column_config.NumberColumn("Current step conversion", format="percent"),
        "bookings_per_1pp": st.column_config.NumberColumn("Bookings per +1 pp", format="%.1f")})
    grid = scenarios.sensitivity_grid(base)
    z = grid.drop(columns="abv_change_pct").to_numpy()
    fig = go.Figure(go.Heatmap(z=z, x=list(grid.columns[1:]), y=[f"{v:+.1f}% ABV" for v in grid["abv_change_pct"]],
                               colorscale=[[0, COLORS[7]], [0.5, PALETTE["surface"]], [1, COLORS[0]]], zmid=0,
                               text=[[dc.money_short(v) for v in r] for r in z], texttemplate="%{text}",
                               hovertemplate="%{y}, %{x}: %{text}<extra></extra>"))
    fig.update_layout(title="Net revenue change: completion lift x booking value change", xaxis_title="Completion lift")
    st.plotly_chart(style(fig, 300), width="stretch")
    for a in p.assumptions:
        st.markdown(f"- {esc(a)}", unsafe_allow_html=True)


# ------------------------------------------------------------------ forecasting
@st.cache_resource(show_spinner=False, max_entries=12)
def _forecast_cached(_campaign, target: str, data_stamp: tuple):
    return forecasting.run_forecast(_campaign, target)


def _forecast(ctx: AppContext, pack) -> None:
    if pack.campaign is None:
        empty_state("No campaign data", "Load campaign performance data first.")
        return
    bid = ctx.brand["id"]
    with st.expander("Forecast settings: what to forecast, weeks ahead and planned spend"):
        c1, c2, c3 = st.columns(3)
        target = c1.selectbox("Forecast", list(forecasting.TARGETS), key=f"fc_t_{bid}",
                              format_func=lambda t: {"bookings": "Weekly bookings", "revenue": "Weekly revenue",
                                                     "conversion_rate": "Weekly conversion rate"}[t])
        weeks = c2.slider("Weeks ahead", 1, 8, 4, key=f"fc_w_{bid}")
        mult = c3.slider("Planned spend vs recent average (%)", -30, 30, 0, 5, key=f"fc_m_{bid}")
    try:
        with loading_skeleton("Fitting forecast models", blocks=2):
            rep = _forecast_cached(pack.campaign, target, dc.stamp(ctx.repo, bid))
    except ValueError as exc:
        st.error(str(exc))
        return
    spend_cols = [c for c in rep.features if c.startswith("spend_")]
    fut = forecasting.future_forecast(rep, pack.campaign, weeks, {c: 1 + mult / 100 for c in spend_cols})
    m = rep.metrics.set_index(["model", "split"])
    scale = 100 if target == "conversion_rate" else 1
    unit_fmt = (lambda v: f"{v * 100:.2f}%") if target == "conversion_rate" else (
        dc.money_short if target == "revenue" else (lambda v: f"{v:,.0f}"))
    takeaway(rep.explain())
    kpi_row([("Selected model", forecasting.MODEL_NAMES[rep.selected], rep.selection_reason),
             ("Test error (WAPE)", f"{m.loc[(rep.selected, 'test'), 'wape']:.1%}", "Absolute error / actual total, test weeks."),
             ("Same-week-last-year error", f"{m.loc[('seasonal_naive', 'test'), 'wape']:.1%}", "Baseline on the same weeks."),
             ("80% range coverage on test", "n/a" if rep.test_coverage is None else f"{rep.test_coverage:.0%}",
              "Share of test weeks inside the range. Close to 80% means the range is honest.")])
    t = rep.table
    fig = go.Figure()
    fig.add_scatter(x=t["week_start"], y=t["actual"] * scale, name="Actual", line=dict(color=COLORS[2]))
    sel = t[t["split"] != "train"]
    fig.add_scatter(x=sel["week_start"], y=sel[rep.selected] * scale, name=f"{forecasting.MODEL_NAMES[rep.selected]} (out of sample)",
                    line=dict(color=COLORS[0], dash="dot"))
    fig.add_scatter(x=fut["week_start"], y=fut["high_80"] * scale, line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=fut["week_start"], y=fut["low_80"] * scale, fill="tonexty", line=dict(width=0),
                    fillcolor=CHART_BAND, name="80% range (projection)")
    fig.add_scatter(x=fut["week_start"], y=fut["forecast"] * scale, name="Forecast (projection)",
                    line=dict(color=COLORS[1], width=3))
    for sp, x0 in (("validation", t.loc[t["split"] == "validation", "week_start"].min()),
                   ("test", t.loc[t["split"] == "test", "week_start"].min())):
        fig.add_vline(x=x0, line_dash="dash", line_color=PALETTE["muted"])
    fig.update_layout(title="Actual, out of sample predictions and forecast", yaxis_title=target.replace("_", " "))
    st.plotly_chart(style(fig, 360), width="stretch")
    with st.expander("Details: the forecast table, assumptions, model comparison and residuals"):
        _forecast_details(rep, fut, t, target, mult, scale, unit_fmt)


def _forecast_details(rep, fut, t, target: str, mult: int, scale: float, unit_fmt) -> None:
    st.caption("Three models compete on weeks they never saw. The simple 'same week last year' rule is kept unless a "
               "model beats it; a complex model must beat a simpler one by a clear margin.")
    show = fut[["week_start", "forecast", "low_80", "high_80", "holiday_days"]].copy()
    for c in ("forecast", "low_80", "high_80"):
        show[c] = show[c].map(unit_fmt)
    st.dataframe(show.rename(columns={"week_start": "Week starting", "forecast": "Forecast", "low_80": "Low (80%)",
                                      "high_80": "High (80%)", "holiday_days": "Holiday days"}),
                 hide_index=True, width="stretch")
    st.caption(f"Assumptions: weekly spend per channel = last 4 weeks' average x {1 + mult / 100:.2f}; no promotion days; "
               "holidays from the calendar; customer and offer mix held at the last observed week. Ranges widen with the "
               "square root of the horizon.")
    mt = rep.metrics.copy()
    mt["model"] = mt["model"].map(forecasting.MODEL_NAMES)
    st.dataframe(mt, hide_index=True, width="stretch", column_config={
        "mae": st.column_config.NumberColumn("MAE", format="%.4f" if target == "conversion_rate" else "%.1f"),
        "rmse": st.column_config.NumberColumn("RMSE", format="%.4f" if target == "conversion_rate" else "%.1f"),
        "wape": st.column_config.NumberColumn("WAPE", format="percent")})
    if len(rep.importance):
        imp = rep.importance.head(10).copy()
        imp["feature"] = imp["feature"].map(lambda f: rep.feature_labels.get(f, f))
        fig = go.Figure(go.Bar(x=imp["value"], y=imp["feature"], orientation="h", marker_color=COLORS[0]))
        fig.update_layout(title=f"What the model relies on ({imp['kind'].iloc[0]})", yaxis=dict(autorange="reversed"))
        st.plotly_chart(style(fig, 320), width="stretch")
        st.caption("Importance shows what the model uses to predict, not what causes bookings.")
    oos = t[t["split"] != "train"]
    resid = (oos["actual"] - oos[rep.selected]) * scale
    fig = go.Figure(go.Bar(x=oos["week_start"], y=resid, marker_color=COLORS[3]))
    fig.update_layout(title="Out of sample residuals (actual minus predicted)")
    st.plotly_chart(style(fig, 240), width="stretch")
    for n in rep.notes + rep.limitations:
        st.markdown(f"- {esc(n)}", unsafe_allow_html=True)


# ------------------------------------------------------------------ MMM
def _mmm_guard(ctx: AppContext, pack) -> object | None:
    if not dc.is_travel(ctx.brand):
        empty_state("Available for the travel case", "The educational MMM needs about three years of weekly "
                    "spend by channel. Only the travel case has that, so it is not run for other brands.")
        return None
    return pack.mmm


def _mmm(ctx: AppContext, pack) -> None:
    res = _mmm_guard(ctx, pack)
    if res is None:
        return
    st.markdown(badge("warn", mmm_mod.MODEL_LABEL), unsafe_allow_html=True)
    st.caption("A regularized regression with carryover (adstock) and diminishing returns (saturation) on 156 "
               "weeks. The true answer for this series is known, so you can see how close the model gets. "
               "It shows associations under modelling assumptions, not proof of causal incrementality.")
    g = res.gate
    kpi_row([("Holdout error (WAPE)", f"{res.test_metrics['wape']:.1%}", "Last 26 weeks, never used to choose settings."),
             ("Same-week-last-year error", f"{res.naive_test_metrics['wape']:.1%}", None),
             ("Holdout R squared", f"{res.test_metrics['r2']:.2f}", None),
             ("Quality gate", "Passed" if g["passed"] else "Failed", "; ".join(g["issues"]) or "All checks passed.")])
    data = dc.mmm_result()[1]
    hold = mmm_mod.holdout_predictions(res, data)
    fig = go.Figure()
    fig.add_scatter(x=res.weeks, y=res.y, name="Actual bookings", line=dict(color=COLORS[2]))
    fig.add_scatter(x=res.weeks, y=res.fitted, name="Modeled (all weeks)", line=dict(color=COLORS[0], dash="dot"))
    fig.add_scatter(x=res.weeks.iloc[res.n_train:], y=hold[res.n_train:], name="Holdout prediction",
                    line=dict(color=COLORS[1], width=3))
    fig.add_vline(x=res.weeks.iloc[res.n_train], line_dash="dash", line_color=PALETTE["muted"])
    fig.update_layout(title="Actual vs modeled weekly bookings", yaxis_title="Bookings")
    st.plotly_chart(style(fig, 320), width="stretch")
    dec = res.decomposition_table(52)
    fig = go.Figure(go.Bar(x=dec["bookings"], y=dec["component"], orientation="h", marker_color=COLORS[0],
                           text=[f"{v:,.0f}" for v in dec["bookings"]], textposition="auto"))
    fig.update_layout(title="Modeled bookings by source, last 52 weeks", yaxis=dict(autorange="reversed"))
    st.plotly_chart(style(fig, 300), width="stretch")

    st.markdown("#### Four different ROAS numbers")
    obs = mmm_mod.observed_roas_from_campaign(pack.campaign) if pack.campaign is not None else {}
    r = res.roas.merge(res.bootstrap, on="channel")
    r["observed_roas_last_touch"] = r["key"].map(obs)
    st.dataframe(r[["channel", "spend", "observed_roas_last_touch", "incremental_roas", "iroas_p05", "iroas_p95",
                    "marginal_roas", "true_incremental_roas"]], hide_index=True, width="stretch", column_config={
        "channel": "Channel", "spend": st.column_config.NumberColumn("Spend, 52 weeks", format="$%.0f"),
        "observed_roas_last_touch": st.column_config.NumberColumn(
            "Observed ROAS (last touch)", format="%.2f",
            help="Revenue credited to the channel / spend, from the transactional campaign file. Credits every sale "
                 "the channel touched, including sales that would have happened anyway."),
        "incremental_roas": st.column_config.NumberColumn("Modeled iROAS", format="%.2f",
                                                          help="Modeled incremental revenue / spend over 52 weeks."),
        "iroas_p05": st.column_config.NumberColumn("90% range low", format="%.2f", help="Block bootstrap 5th percentile."),
        "iroas_p95": st.column_config.NumberColumn("90% range high", format="%.2f"),
        "marginal_roas": st.column_config.NumberColumn("Marginal ROAS", format="%.2f",
                                                       help="Revenue from the next dollar at current spend."),
        "true_incremental_roas": st.column_config.NumberColumn(
            "True iROAS (known answer)", format="%.2f",
            help="The known true value for this series, used to check the model. Real data never has this column.")})
    big = r.assign(err=(r["incremental_roas"] - r["true_incremental_roas"]).abs() / r["true_incremental_roas"])
    worst = big.sort_values("err", ascending=False).iloc[0]
    if worst["err"] > 0.25:
        st.warning(md_safe(f"Calibration lesson: the model's iROAS for {worst['channel']} is {worst['incremental_roas']:.2f} versus "
                   f"a true {worst['true_incremental_roas']:.2f}. The adstock and saturation settings chosen by "
                   "cross-validation fit bookings well but attribute them imperfectly. In real work, MMM estimates should "
                   "be calibrated with lift tests before money moves."))
    st.caption("Observed ROAS comes from the transactional campaign file; modeled iROAS from the separate "
               "156-week MMM series. They are shown together to contrast the concepts, not to reconcile them.")
    ch = st.selectbox("Response curve", res.channels, format_func=lambda c: mmm_mod.CHANNEL_LABELS.get(c, c),
                      key="mmm_curve")
    lo, hi = res.observed_range(ch)
    xs = np.linspace(0, hi * 1.6, 80)
    ys = res.response(ch, xs)
    fig = go.Figure()
    fig.add_scatter(x=xs[xs <= hi], y=ys[xs <= hi], name="Inside observed spend", line=dict(color=COLORS[0], width=3))
    fig.add_scatter(x=xs[xs >= hi], y=ys[xs >= hi], name="Extrapolated (above observed max)",
                    line=dict(color=COLORS[3], dash="dash"))
    cur = res.current_spend(ch)
    fig.add_scatter(x=[cur], y=[float(res.response(ch, cur))], mode="markers", marker=dict(size=12, color=COLORS[1]),
                    name="Current weekly spend")
    fig.update_layout(title=f"Weekly bookings vs weekly spend: {mmm_mod.CHANNEL_LABELS.get(ch, ch)}",
                      xaxis_title="Weekly spend (USD)", yaxis_title="Modeled weekly bookings")
    st.plotly_chart(style(fig, 320), width="stretch")
    with st.expander("Diagnostics: settings, multicollinearity, autocorrelation, sensitivity"):
        params = pd.DataFrame([{"channel": mmm_mod.CHANNEL_LABELS.get(c, c), "adstock_theta": p[0],
                                "half_saturation_spend": p[1] * 1000, "shape": p[2], "VIF": res.vif.get(c)}
                               for c, p in res.params.items()])
        st.dataframe(params, hide_index=True, width="stretch", column_config={
            "adstock_theta": st.column_config.NumberColumn("Carryover (theta)", format="%.2f"),
            "half_saturation_spend": st.column_config.NumberColumn("Half saturation weekly spend", format="$%.0f"),
            "shape": st.column_config.NumberColumn("Hill shape", format="%.1f"),
            "VIF": st.column_config.NumberColumn("VIF", format="%.2f", help="Above 10 signals multicollinearity.")})
        st.caption(f"Ridge penalty alpha = {res.alpha}. Durbin-Watson = {res.durbin_watson:.2f} (near 2 means little "
                   "residual autocorrelation).")
        st.markdown("**iROAS range when one channel's settings move to neighbouring values**")
        st.dataframe(res.sensitivity, hide_index=True, width="stretch")
        st.markdown("**Spend correlation between channels**")
        st.dataframe(res.corr.round(2), width="stretch")
        for n in res.notes + res.limitations:
            st.markdown(f"- {esc(n)}", unsafe_allow_html=True)


# ------------------------------------------------------------------ budget optimizer
def _optimizer(ctx: AppContext, pack) -> None:
    res = _mmm_guard(ctx, pack)
    if res is None:
        return
    st.markdown(badge("warn", "Based on the educational MMM"), unsafe_allow_html=True)
    if not res.gate["passed"]:
        st.error("Optimization is disabled because the MMM failed its quality gate: " + "; ".join(res.gate["issues"]))
        return
    cur_total = sum(res.current_spend(c) for c in res.channels)
    top = st.container()
    bounds, locked = {}, {}
    with st.expander("Budget settings: weekly budget, objective, bounds and locks"):
        st.caption("Moves weekly budget between channels until the marginal return is as equal as the bounds allow. By "
                   "default each channel stays inside the spend range it has actually had, so the curves are not "
                   "extrapolated.")
        c1, c2, c3 = st.columns(3)
        budget = c1.number_input("Weekly budget ($)", 1000.0, 200000.0, float(round(cur_total, -2)), 500.0, key="opt_budget")
        objective = c2.selectbox("Objective", list(optimizer.OBJECTIVES), format_func=optimizer.OBJECTIVES.get, key="opt_obj")
        margin = c3.slider("Contribution margin (assumption)", 0.05, 0.6, 0.30, 0.05, key="opt_margin") \
            if objective == "contribution" else None
        allow = st.checkbox("Allow spend above the observed maximum (extrapolation)", key="opt_extrap")
        st.markdown("**Channel bounds and locks**")
        for c in res.channels:
            lo, hi = optimizer.default_bounds(res)[c]
            a, b, l_ = st.columns([2, 2, 1], vertical_alignment="bottom")
            name = mmm_mod.CHANNEL_LABELS.get(c, c)
            mn = a.number_input(f"{name} min ($/wk)", 0.0, hi * 3, 0.0, 100.0, key=f"opt_min_{c}")
            mx = b.number_input(f"{name} max ($/wk)", 0.0, hi * 3, float(round(hi * (1.5 if allow else 1.0), 0)), 100.0,
                                key=f"opt_max_{c}")
            bounds[c] = (mn, mx)
            if l_.checkbox("Lock", key=f"opt_lock_{c}", help="Keep this channel at its current spend."):
                locked[c] = res.current_spend(c)
    try:
        a = optimizer.optimize(res, budget, bounds, locked, objective, margin)
    except ValueError as exc:
        st.error(str(exc))
        return
    tt = a.totals
    t = a.table
    with top:
        takeaway(f"Moving budget between channels adds about {tt['incremental_bookings']:+.1f} modeled bookings a week "
                 f"({dc.money_short(tt['incremental_revenue'])} revenue). Treat it as a test plan: validate the largest "
                 "shift with a holdout before moving budget at scale.")
        kpi_row([("Current weekly spend", dc.money(a.current_total), None),
                 ("Proposed weekly spend", dc.money(tt["proposed_spend"]), f"Unspent: {dc.money(a.unspent)}" if a.unspent else None),
                 ("Modeled extra bookings / week", f"{tt['incremental_bookings']:+.1f}", "Proposed minus current, on the model."),
                 ("Modeled extra revenue / week", dc.money_short(tt["incremental_revenue"]), "Modeled, not realized.")])
        show_warnings(a.warnings)
        fig = go.Figure()
        fig.add_bar(x=t["channel"], y=t["current_spend"], name="Current", marker_color=COLORS[2])
        fig.add_bar(x=t["channel"], y=t["proposed_spend"], name="Proposed", marker_color=COLORS[0])
        fig.update_layout(barmode="group", title="Weekly spend: current vs proposed", yaxis_title="USD per week")
        st.plotly_chart(style(fig, 300), width="stretch")
    with st.expander("Details: channel table, sensitivity and scenario comparison"):
        _optimizer_details(res, a, t, budget, objective, margin)


def _optimizer_details(res, a, t, budget, objective, margin) -> None:
    st.dataframe(t.drop(columns=["key"], errors="ignore"), hide_index=True, width="stretch", column_config={
        "channel": "Channel",
        "current_spend": st.column_config.NumberColumn("Current $/wk", format="$%.0f"),
        "proposed_spend": st.column_config.NumberColumn("Proposed $/wk", format="$%.0f"),
        "current_bookings": st.column_config.NumberColumn("Modeled bookings now", format="%.1f"),
        "proposed_bookings": st.column_config.NumberColumn("Modeled bookings proposed", format="%.1f"),
        "change": st.column_config.NumberColumn("Change $/wk", format="$%+.0f"),
        "marginal_roas_current": st.column_config.NumberColumn("Marginal ROAS now", format="%.2f"),
        "marginal_roas_proposed": st.column_config.NumberColumn("Marginal ROAS at proposal", format="%.2f"),
        "observed_max": st.column_config.NumberColumn("Max observed $/wk", format="$%.0f"),
        "weeks_at_or_above": st.column_config.NumberColumn(
            "Share of weeks at or above proposal", format="percent",
            help="Historical support for the proposed level. Low values mean the curve is less certain there."),
        "locked": "Locked"})
    st.markdown("#### What if every response curve is 20% weaker or stronger?")
    s = optimizer.sensitivity(res, budget, objective, margin=margin)
    st.dataframe(s, hide_index=True, width="stretch")
    st.caption("If the proposed split changes a lot across these rows, the recommendation is fragile.")
    st.markdown("#### Compare budget scenarios (exploratory)")
    st.markdown(badge("warn", "Exploratory: modeled response curves, not measured incremental impact"),
                unsafe_allow_html=True)
    cur = {c: res.current_spend(c) for c in res.channels}
    proposed = dict(zip(t["key"], t["proposed_spend"])) if "key" in t else cur
    pct = st.slider("Across-the-board change for the 'scaled' scenario", -30, 30, -10, 5, key="opt_sc_pct",
                    format="%d%%")
    even = {c: sum(cur.values()) / len(cur) for c in res.channels}
    scen = {"Current split": cur, "Optimizer proposal": proposed,
            f"Current split {pct:+d}%": {c: v * (1 + pct / 100) for c, v in cur.items()},
            "Even split, same total": even}
    comp = optimizer.compare_scenarios(res, scen, margin=margin if margin else 0.30)
    st.dataframe(comp, hide_index=True, width="stretch", column_config={
        "scenario": "Scenario",
        "weekly_spend": st.column_config.NumberColumn("Weekly spend", format="$%.0f"),
        "modeled_media_bookings": st.column_config.NumberColumn("Modeled media bookings / wk", format="%.1f"),
        "modeled_media_revenue": st.column_config.NumberColumn("Modeled media revenue / wk", format="$%.0f"),
        "cost_per_modeled_booking": st.column_config.NumberColumn("Spend per modeled booking", format="$%.0f"),
        "modeled_contribution": st.column_config.NumberColumn("Modeled contribution / wk", format="$%.0f"),
        "bookings_vs_first": st.column_config.NumberColumn("Bookings vs current", format="%+.1f"),
        "beyond_observed_spend": "Channels above observed max"})
    st.caption("Media bookings only (baseline demand excluded). The margin assumption is used for contribution. "
               "Scenarios that put a channel above its highest observed weekly spend are extrapolations.")


# ------------------------------------------------------------------ periods
def _periods(ctx: AppContext, pack) -> None:
    df = pack.campaign
    if df is None:
        empty_state("No campaign data", "Load campaign performance data first.")
        return
    bid = ctx.brand["id"]
    dmin, dmax = df["date"].min().date(), df["date"].max().date()
    prior = None
    with st.expander("Comparison settings: year, month, week or custom"):
        c1, c2, c3 = st.columns(3)
        mode = c1.selectbox("Comparison", list(periods.MODES), format_func=periods.MODES.get, key=f"pd_mode_{bid}")
        default_start = {"yoy": date(dmax.year, 1, 1), "mom": date(dmax.year, dmax.month, 1),
                         "wow": dmax - pd.Timedelta(days=6).to_pytimedelta(), "custom": date(dmax.year, 1, 1)}[mode]
        start = c2.date_input("Start", max(default_start, dmin), dmin, dmax, key=f"pd_s_{bid}_{mode}")
        end = c3.date_input("End", dmax, dmin, dmax, key=f"pd_e_{bid}_{mode}")
        if mode == "custom":
            d1, d2 = st.columns(2)
            ps = d1.date_input("Comparison start", date(dmin.year, 1, 1), dmin, dmax, key=f"pd_ps_{bid}")
            pe = d2.date_input("Comparison end", date(dmin.year, 12, 31) if dmin.year < dmax.year else dmax, dmin, dmax,
                               key=f"pd_pe_{bid}")
            prior = (ps, pe)
    try:
        cmp = periods.compare(df, start, end, mode, prior)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.caption(f"Selected {cmp.current_window[0]} to {cmp.current_window[1]} vs comparison {cmp.prior_window[0]} to "
               f"{cmp.prior_window[1]}.")
    if cmp.drivers is not None:
        d = cmp.drivers
        total = float(d["effect"].sum())
        fig = go.Figure(go.Waterfall(x=list(d["driver"]) + ["Total change"], measure=["relative"] * len(d) + ["total"],
                                     y=list(d["effect"]) + [total], textposition="outside",
                                     text=[dc.money_short(v) for v in list(d["effect"]) + [total]],
                                     increasing={"marker": {"color": COLORS[0]}}, decreasing={"marker": {"color": COLORS[3]}},
                                     totals={"marker": {"color": COLORS[1]}}))
        fig.update_layout(title="What explains the revenue change? (exact split, no residual)", yaxis_title="USD")
        st.plotly_chart(style(fig, 320), width="stretch")
        st.caption("Revenue = visitors x conversion rate x average booking value, split with the log mean (LMDI) method, "
                   "so the three parts add up exactly to the total change. The split is arithmetic, not causal.")
    with st.expander("Details: the metric table, notes and the change by segment"):
        _period_details(ctx, df, cmp, start, end)


def _period_details(ctx, df, cmp, start, end) -> None:
    bid = ctx.brand["id"]
    for n in cmp.notes:
        st.warning(n)
    t = cmp.table.copy()
    t["Selected"] = [_fmt(v, k) for v, k in zip(t["current"], t["kind"])]
    t["Comparison"] = [_fmt(v, k) for v, k in zip(t["prior"], t["kind"])]
    t["Change"] = [("n/a" if c is None or pd.isna(c) else (f"{c:+.2f} pp" if u == "pp" else f"{c * 100:+.1f}%"))
                   for c, u in zip(t["change"], t["change_unit"])]
    st.dataframe(t[["metric", "Selected", "Comparison", "Change"]].rename(columns={"metric": "Metric"}),
                 hide_index=True, width="stretch")
    st.caption("Rates change in percentage points (pp); amounts in percent. ROAS uses paid channels only.")
    dim = st.selectbox("Break the change down by", [c for c in ("channel", "customer_type", "offer_type", "campaign")
                                                    if c in df.columns], key=f"pd_dim_{bid}")
    seg = periods.segment_decomposition(df, cmp, dim)
    st.dataframe(seg, hide_index=True, width="stretch", column_config={
        "current": st.column_config.NumberColumn("Selected revenue", format="$%.0f"),
        "prior": st.column_config.NumberColumn("Comparison revenue", format="$%.0f"),
        "change": st.column_config.NumberColumn("Change", format="$%.0f"),
        "share_of_change": st.column_config.NumberColumn("Share of total change", format="percent"),
        "growth": st.column_config.NumberColumn("Growth", format="percent")})
    st.caption(md_safe(f"Segment changes sum to {dc.money(float(seg['change'].sum()))}, the total revenue change."))
    st.markdown("#### Channel performance in the selected period")
    st.dataframe(periods.channel_table(df, start, end), hide_index=True, width="stretch", column_config={
        "revenue": st.column_config.NumberColumn("Revenue", format="$%.0f"),
        "spend": st.column_config.NumberColumn("Spend", format="$%.0f"),
        "conversion_rate": st.column_config.NumberColumn("Conversion", format="percent"),
        "revenue_per_visitor": st.column_config.NumberColumn("Revenue / visitor", format="$%.2f"),
        "roas": st.column_config.NumberColumn("ROAS (paid only)", format="%.2f"),
        "cost_per_booking": st.column_config.NumberColumn("Cost / booking", format="$%.0f")})


# ------------------------------------------------------------------ funnel opportunities
def _funnel(ctx: AppContext, pack) -> None:
    ft = pack.bundle.funnel_table
    if ft is None:
        empty_state("No journey data", "Load the booking-journey dataset to see funnel opportunities.")
        return
    fl = pack.funnel_losses
    st.caption("The step that loses the most people and the step with the highest abandonment rate are often different. "
               "Revenue opportunity combines both: how many people are eligible and what they are worth downstream.")
    if fl:
        c1, c2 = st.columns(2)
        c1.metric("Largest absolute loss", f"{fl['absolute_loss']:,.0f} visitors", help=fl["absolute_step"])
        c1.caption(f"{fl['absolute_step']} ({fl['absolute_rate']:.1%} abandon)")
        c2.metric("Highest abandonment rate", f"{fl['relative_rate']:.1%}", help=fl["relative_step"])
        c2.caption(f"{fl['relative_step']} ({fl['relative_loss']:,.0f} visitors)")
    if pack.stage_opps is not None:
        so = pack.stage_opps
        fig = go.Figure(go.Bar(x=so["incremental_revenue_per_pp"], y=so["step"], orientation="h", marker_color=COLORS[0],
                               text=[dc.money_short(v) for v in so["incremental_revenue_per_pp"]], textposition="auto"))
        fig.update_layout(title="Projected net revenue from +1 pp at each step", yaxis=dict(autorange="reversed"),
                          xaxis_title="USD over the selected window (projection)")
        st.plotly_chart(style(fig, 300), width="stretch")
        st.caption("Projection: +1 pp at one step with every other step held at its observed rate, applied to that "
                   "step's eligible visitors, valued at the observed average booking value.")
    with st.expander("Details: the funnel by segment, and from observation to test"):
        _funnel_details(ctx, pack)


def _funnel_details(ctx, pack) -> None:
    if pack.journey is not None:
        st.markdown("#### Segment the funnel")
        from ..analytics import funnel as fmod
        j = pack.journey
        w = pack.bundle.window
        if w:
            j = j[(j["week_start"].dt.date >= w[0]) & (j["week_start"].dt.date <= w[1])]
        dims = [c for c in ("customer_type", "channel", "campaign_id", "offer_type") if c in j.columns]
        dim = st.selectbox("Segment by", dims, key=f"fn_dim_{ctx.brand['id']}")
        rows = []
        for val, g in j.groupby(dim):
            t = fmod.funnel_table(g)
            loss = fmod.largest_losses(t)
            rows.append({dim: val, "landing": t.iloc[0]["visitors"], "bookings": t.iloc[-1]["visitors"],
                         "conversion": t.iloc[-1]["share_of_landing"], "largest_loss_step": loss.get("absolute_step"),
                         "highest_rate_step": loss.get("relative_step"), "highest_rate": loss.get("relative_rate")})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
            "landing": st.column_config.NumberColumn("Landing visitors", format="%.0f"),
            "bookings": st.column_config.NumberColumn("Bookings", format="%.0f"),
            "conversion": st.column_config.NumberColumn("Landing to booking", format="percent"),
            "highest_rate": st.column_config.NumberColumn("Highest abandonment", format="percent")})
        st.caption("Device type is not recorded in this dataset, so device segmentation is not available rather than "
                   "estimated.")
    st.markdown("#### From observation to test")
    st.markdown(
        "- **Observation (evidence):** where people leave, from stage counts.\n"
        "- **Friction hypotheses (not causes):** price shown late, cabin choice hard to compare, long checkout form, "
        "availability surprises. The funnel data cannot tell these apart.\n"
        "- **Impact estimate (projection):** the bar chart above, under its stated assumptions.\n"
        "- **Validation:** a randomized test of one change at the chosen step, sized in Experiments under "
        "Sample size.")


# ------------------------------------------------------------------ customers and offers
def _customers_offers(ctx: AppContext, pack) -> None:
    from ..analytics import cohorts as cmod
    b = pack.bundle
    if b.cohort_table is not None:
        ct = b.cohort_table.copy()
        cols = st.columns(3)
        ret = None
        if pack.repeat and pack.repeat.get("repeat_rate") is not None:
            cols[0].metric("Repeat rate in window", f"{pack.repeat['repeat_rate']:.1%}",
                           help="Customers with two or more bookings in the selected window / all customers.")
        if pack.campaign is not None and b.window:
            cac = cmod.acquisition_cost(pack.campaign, *b.window)
            if cac["blended_cost_per_new_customer"] is not None:
                cols[1].metric("Blended spend per new customer", dc.money(cac["blended_cost_per_new_customer"]),
                               help=cac["note"])
        if pack.cohort_frame is not None:
            ret = cmod.cohort_retention(pack.cohort_frame)
            if len(ret):
                cols[2].metric("12-month rebooking, first cohort", f"{ret['retention_rate'].iloc[0]:.1%}",
                               help="Share of customers acquired in that quarter who booked again within 365 days.")
        with st.expander("Details: the customer table and cohort retention"):
            st.dataframe(ct.drop(columns=["customer_class"]), hide_index=True, width="stretch", column_config={
                "label": "Customer type", "revenue": st.column_config.NumberColumn("Revenue", format="$%.0f"),
                "avg_booking_value": st.column_config.NumberColumn("Avg booking value", format="$%.0f"),
                "bookings_per_customer": st.column_config.NumberColumn("Bookings / customer", format="%.2f"),
                "revenue_share": st.column_config.NumberColumn("Revenue share", format="percent"),
                "visitors": st.column_config.NumberColumn("Visitors", format="%.0f"),
                "conversion_rate": st.column_config.NumberColumn("Conversion", format="percent"),
                "revenue_per_visitor": st.column_config.NumberColumn("Revenue / visitor", format="$%.2f")})
            if ret is not None and len(ret):
                st.markdown("**Cohort retention (only cohorts with a full year of follow up)**")
                st.dataframe(ret, hide_index=True, width="stretch", column_config={
                    "retention_rate": st.column_config.NumberColumn("Rebooked within 365 days", format="percent")})
    if pack.fair_offers is not None and len(pack.fair_offers):
        st.markdown("#### Offers compared fairly: returning customers only")
        st.markdown(badge("warn", "Observational, not incremental"), unsafe_allow_html=True)
        st.caption("The Loyalty Offer is only shown to returning customers, so it is compared with No Offer inside that "
                   "same group. This removes one difference between the audiences, not all of them.")
        fo = pack.fair_offers
        fig = go.Figure()
        d = fo[fo["offer_type"] != "No Offer"]
        fig.add_scatter(x=d["difference_vs_no_offer_pp"], y=d["offer_type"], mode="markers",
                        marker=dict(size=12, color=COLORS[0]),
                        error_x=dict(type="data", symmetric=False, array=d["diff_high_pp"] - d["difference_vs_no_offer_pp"],
                                     arrayminus=d["difference_vs_no_offer_pp"] - d["diff_low_pp"]))
        fig.add_vline(x=0, line_dash="dash", line_color=PALETTE["muted"])
        fig.update_layout(title="Conversion difference vs No Offer (pp, 95% interval)", xaxis_title="Percentage points",
                          showlegend=False)
        st.plotly_chart(style(fig, 260), width="stretch")
        with st.expander("Details: the fair offer table"):
            st.dataframe(fo, hide_index=True, width="stretch", column_config={
                "conversion_rate": st.column_config.NumberColumn("Conversion", format="percent"),
                "difference_vs_no_offer_pp": st.column_config.NumberColumn("Diff vs No Offer (pp)", format="%+.2f"),
                "diff_low_pp": st.column_config.NumberColumn("Low", format="%+.2f"),
                "diff_high_pp": st.column_config.NumberColumn("High", format="%+.2f"),
                "revenue_per_visitor": st.column_config.NumberColumn("Revenue / visitor", format="$%.2f"),
                "avg_booking_value": st.column_config.NumberColumn("Avg booking value", format="$%.0f")})
        from ..analytics.offers import CAUSAL_NOTE, SELECTION_NOTE
        st.caption(SELECTION_NOTE + " " + CAUSAL_NOTE)
    if pack.eligibility is not None and b.offer_table is not None:
        with st.expander("Eligibility and all customer offer table"):
            st.dataframe(pack.eligibility, hide_index=True, width="stretch")
            st.dataframe(b.offer_table, hide_index=True, width="stretch", column_config={
                "conversion_rate": st.column_config.NumberColumn("Conversion", format="percent"),
                "revenue": st.column_config.NumberColumn("Net revenue", format="$%.0f"),
                "gross_revenue": st.column_config.NumberColumn("Gross revenue", format="$%.0f"),
                "discount_cost": st.column_config.NumberColumn("Discount cost", format="$%.0f"),
                "revenue_per_visitor": st.column_config.NumberColumn("Revenue / visitor", format="$%.2f"),
                "avg_booking_value": st.column_config.NumberColumn("Avg booking value", format="$%.0f")})
            show_warnings(b.offer_warnings)


# ------------------------------------------------------------------ AI recommendations
CATEGORY_LABELS = {"descriptive": "What happened", "diagnostic": "Associated factors", "predictive": "What is likely next",
                   "prescriptive": "What to do"}
EVIDENCE_LABELS = {"evidence": ("real", "Evidence"), "inference": ("ai", "Inference"),
                   "hypothesis": ("warn", "Hypothesis"), "projection": ("demo", "Projection")}


def recommendations_section(ctx: AppContext, pack, compact: bool = False) -> None:
    from ..ai import services
    from ..ui.components import ai_unavailable
    bid = ctx.brand["id"]
    facts = pack.facts()
    if not compact:
        st.caption("Python calculates the facts; the AI (or the offline rule based generator) may only cite them by ID. "
                   "None is acted on until a person approves it.")
    if not compact and not ai_unavailable(ctx.ai):
        if st.button("Generate recommendations", type="primary", key=f"rec_gen_{bid}"):
            try:
                with loading_skeleton("Generating and validating recommendations", blocks=3):
                    out = services.recommend(ctx.ai, ctx.brand, facts, pack.bundle.data_labels)
            except Exception as exc:  # noqa: BLE001 - shown to the user, never a stack trace
                st.error(f"Recommendations could not be generated: {exc}")
            else:
                if out.data:
                    for it in out.data:   # snapshot the cited values so reports stay traceable after data changes
                        it["fact_values"] = {f: facts[f]["display"] for f in it.get("fact_ids", []) if f in facts}
                    ctx.repo.save_recommendations(bid, None, out.data, out.source)
                show_warnings(out.warnings)
                for r in out.extra["validation"]["rejected"]:
                    st.caption(f"Rejected: {r['title']} ({r['reason']})")
    rows = ctx.repo.list_recommendations(bid)
    if not rows:
        if compact:
            st.caption("No recommendations yet. Generate them on the Summary and actions page.")
        else:
            st.caption("No recommendations yet.")
        return
    latest = rows[0]["created_at"]
    shown = [r for r in rows if r["created_at"] == latest] if compact else rows
    shown = sorted(shown, key=lambda r: (r["content"].get("priority", 9), r["created_at"]))
    for r in shown[: 3 if compact else 20]:
        c = r["content"]
        rend = lambda t: md_safe(esc(render_with_facts(t, facts)[0]))  # noqa: E731
        k, ev = EVIDENCE_LABELS[c["evidence_type"]]
        status = r["status"]
        head = (f"**{c['priority']}. {esc(c['title'])}** " + badge(k, ev) + " " + ai_badge(r["ai_source"]) + " " +
                badge("approved" if status == "approved" else ("warn" if status == "rejected" else "muted"),
                      RECO_STATUSES[status]))
        with st.container(border=True):
            st.markdown(head, unsafe_allow_html=True)
            st.markdown(f"**Action:** {rend(c['recommended_action'])}", unsafe_allow_html=True)
            if compact:
                st.markdown(f"{rend(c['observation'])}  \n**Expected impact:** {rend(c['expected_impact'])}",
                            unsafe_allow_html=True)
                continue
            with st.expander("Review it: evidence, assumptions, risks and validation"):
                st.markdown(f"<span class='mi-sub'>{esc(CATEGORY_LABELS[c['category']])}</span>", unsafe_allow_html=True)
                st.markdown(f"{rend(c['observation'])}  \n**Expected impact:** {rend(c['expected_impact'])}",
                            unsafe_allow_html=True)
                st.markdown(f"- **Evidence:** {rend(c['evidence'])}\n- **Hypothesis (interpretation, not proven):** {rend(c['interpretation'])}\n"
                            f"- **Confidence:** {esc(c['confidence'])}\n"
                            f"- **Assumptions:** {esc('; '.join(c.get('assumptions') or []) or 'none stated')}\n"
                            f"- **Risks:** {esc('; '.join(c.get('risks') or []) or 'none stated')}\n"
                            f"- **Validation experiment:** {rend(c['validation_experiment'])}\n"
                            f"- **Success metric:** {rend(c['success_metric'])}\n"
                            f"- **Facts cited:** {esc(', '.join(c['fact_ids']))}", unsafe_allow_html=True)
                if status == "pending_review":
                    with st.form(f"rec_rev_{r['id']}"):
                        choice = st.radio("Review", ["approved", "rejected"], format_func=RECO_STATUSES.get,
                                          horizontal=True, key=f"rec_ch_{r['id']}")
                        why = st.text_input("Reviewer note (required)", key=f"rec_why_{r['id']}")
                        if st.form_submit_button("Save review"):
                            try:
                                ctx.repo.review_recommendation(r["id"], bid, choice, why)
                            except ValueError as exc:
                                st.error(str(exc))
                            else:
                                st.success("Review saved.")
                else:
                    st.caption(f"Reviewed {r['reviewed_at']}: {r['reviewer_note']}")
