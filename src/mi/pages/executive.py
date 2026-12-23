"""Executive Overview: five questions a manager asks, answered from the same calculations as every other page."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from ..analytics.offers import CAUSAL_NOTE
from ..context import AppContext, go as nav
from ..repositories import ALL_DECISION_LABELS
from ..ui.charts import COLORS, style
from ..ui.components import badge, empty_state, esc, md_safe, page_header
from . import decision_common as dc


LEVELS = {1: "Descriptive", 2: "Descriptive (associations)", 3: "Predictive", 4: "Prescriptive", 5: "Prescriptive (projection)"}


def _q(n: int, text: str) -> None:
    st.markdown(f'<p class="mi-exec-q"><span class="mi-exec-n">{n}</span>{esc(text)}'
                f'<span class="mi-exec-level">{LEVELS[n]}</span></p>', unsafe_allow_html=True)


def render(ctx: AppContext) -> None:
    page_header('Summary and actions', 'What happened, why might it have happened, and what should we do?')
    if ctx.brand is None:
        empty_state("Data is loading", "Reload the page in a moment.")
        return
    if not ctx.repo.list_perf_datasets(ctx.brand["id"]):
        empty_state("No performance data yet", "Load data in Channel performance > More tools > Data. Back to the Overview "
                    "page.", "Open Overview", lambda: nav("Overview"), key="ex_empty")
        return
    pack = dc.get_pack(ctx)
    b = pack.bundle
    y = b.yoy
    if b.window:
        st.caption(f"Window: {b.window[0]} to {b.window[1]} vs the same days a year earlier. "
                   + ", ".join(esc(x) for x in b.data_labels) + ".")

    # 1. What happened
    _q(1, "What happened?")
    st.markdown(dc.label("observed"), unsafe_allow_html=True)
    if y is not None:
        cur, ch = y.current, y.changes
        cols = st.columns(4)
        cols[0].metric("Revenue", dc.money_short(cur.get("revenue")),
                       None if ch.get("revenue") is None else f"{ch['revenue']:+.1%} YoY")
        cols[1].metric("Bookings", f"{cur.get('conversions', 0):,.0f}",
                       None if ch.get("conversions") is None else f"{ch['conversions']:+.1%} YoY")
        cols[2].metric("Conversion rate", f"{(cur.get('conversion_rate') or 0):.2%}",
                       None if ch.get("conversion_rate") is None else f"{ch['conversion_rate']:+.2f} pp YoY",
                       help="Bookings / visitors. Change in percentage points.")
        cols[3].metric("Average booking value", dc.money(cur.get("avg_booking_value")),
                       None if ch.get("avg_booking_value") is None else f"{ch['avg_booking_value']:+.1%} YoY")
        if pack.campaign is not None:
            with st.expander("Weekly revenue chart"):
                wk = pack.campaign.set_index("date").resample("W-MON", label="left", closed="left")["revenue"].sum()
                fig = go.Figure(go.Scatter(x=wk.index, y=wk.values, line=dict(color=COLORS[0]), name="Weekly revenue"))
                fig.update_layout(title="Weekly revenue", yaxis_title="USD")
                st.plotly_chart(style(fig, 240), width="stretch")

    # 2. Associated factors
    _q(2, "Which factors are associated with the change?")
    if pack.period is not None and pack.period.drivers is not None:
        d = pack.period.drivers
        parts = [f"{r['driver'].lower()} {dc.money_short(r['effect'])}" for _, r in d.iterrows()]
        st.markdown(md_safe(f"Revenue change split exactly into drivers: {esc(', '.join(parts))}."))
    fl = pack.funnel_losses
    if fl:
        st.markdown(f"**Funnel.** Most visitors are lost at *{esc(fl['absolute_step'])}* "
                    f"({fl['absolute_loss']:,.0f}); the highest abandonment rate is at *{esc(fl['relative_step'])}* "
                    f"({fl['relative_rate']:.1%}).", unsafe_allow_html=True)
    with st.expander("Customers, offers and channels"):
        if b.cohort_table is not None:
            ct = b.cohort_table.set_index("customer_class")
            if "returning" in ct.index and ct.loc["returning", "conversion_rate"] is not None:
                st.markdown(f"**Customers.** Returning visitors convert at {ct.loc['returning', 'conversion_rate']:.2%} vs "
                            f"{ct.loc['first_time', 'conversion_rate']:.2%} for first time visitors; returning customers "
                            f"bring {ct.loc['returning', 'revenue_share']:.0%} of revenue.")
        fo = pack.fair_offers
        if fo is not None and len(fo):
            lo = fo[fo["offer_type"] == "Loyalty Offer"]
            if len(lo):
                r = lo.iloc[0]
                st.markdown(f"**Offers.** Among returning customers, Loyalty Offer conversion is "
                            f"{r['difference_vs_no_offer_pp']:+.2f} pp vs No Offer (95% interval "
                            f"{r['diff_low_pp']:+.2f} to {r['diff_high_pp']:+.2f}). Association, not incrementality.")
        if pack.campaign is not None and b.window:
            from ..analytics import periods
            chn = periods.channel_table(pack.campaign, *b.window)
            top = chn.dropna(subset=["roas"]).sort_values("roas", ascending=False).head(1)
            if len(top):
                st.markdown(f"**Channels.** Highest last touch ROAS among paid channels: {esc(top.iloc[0]['channel'])} "
                            f"({top.iloc[0]['roas']:.2f}). Last touch ROAS is not incremental.")
        st.caption(CAUSAL_NOTE)

    # 3. What is likely next
    _q(3, "What is likely to happen next?")
    st.markdown(dc.label("projected"), unsafe_allow_html=True)
    if pack.forecast is not None and pack.forecast_future is not None:
        f, rep = pack.forecast_future, pack.forecast
        m = rep.metrics.set_index(["model", "split"])
        st.markdown(f"Next {len(f)} weeks: about **{f['forecast'].sum():,.0f} bookings** (80% range "
                    f"{f['low_80'].sum():,.0f} to {f['high_80'].sum():,.0f}, summed weekly ranges) if spend stays at the "
                    f"recent average. Held out error {m.loc[(rep.selected, 'test'), 'wape']:.1%} vs "
                    f"{m.loc[('seasonal_naive', 'test'), 'wape']:.1%} for last year's value.")
    else:
        st.caption("No forecast available for this data.")

    # 4. Actions
    _q(4, "What should we do?")
    from .decision_lab import recommendations_section
    recommendations_section(ctx, pack)
    exps = ctx.repo.list_experiment_results(ctx.brand["id"])
    if exps:
        latest = {}
        for r in exps:
            latest.setdefault(r["experiment_id"], r)
        lines = []
        for eid, r in latest.items():
            e = ctx.repo.get_experiment(eid, ctx.brand["id"])
            lines.append(f"{e['title'] if e else eid}: {ALL_DECISION_LABELS.get(r['decision'], r['decision'])}")
        st.markdown("**Experiment status.** " + esc("; ".join(lines)))

    # 5. Financial impact
    _q(5, "What is the potential financial impact?")
    st.markdown(dc.label("projected"), unsafe_allow_html=True)
    if pack.completion_1pp:
        c = pack.completion_1pp
        cols = st.columns(3)
        cols[0].metric("+1 pp booking completion", f"{c['bookings']:+,.0f} bookings", help="Projection over the window.")
        cols[1].metric("Net revenue", dc.money_short(c["net_revenue"]), help="At the observed average booking value.")
        if c.get("break_even_pp") is not None:
            cols[2].metric("Break even lift", f"{c['break_even_pp']:.2f} pp",
                           help=f"Completion lift needed to cover a {c['cost_label']} initiative at a 30% margin (assumption).")
    if pack.stage_opps is not None:
        with st.expander("Projected revenue per +1 pp, by funnel step"):
            so = pack.stage_opps
            fig = go.Figure(go.Bar(x=so["incremental_revenue_per_pp"], y=so["step"], orientation="h",
                                   marker_color=COLORS[0]))
            fig.update_layout(title="Projected revenue per +1 pp, by funnel step", yaxis=dict(autorange="reversed"))
            st.plotly_chart(style(fig, 260), width="stretch")
    st.button("Open Forecast and budget for the full analysis", on_click=nav, args=("Decision Lab",), key="ex_to_lab")
