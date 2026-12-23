from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from ..analytics import funnel
from ..analytics.facts import _fmt
from ..context import AppContext, go as nav_go
from ..ui.charts import COLORS, PALETTE, frame_for, int_config, pct_config, style
from ..ui.components import (badge, empty_state, esc, kpi_row, note, page_header, pick_one, shared_multiselect,
                             source_badge, takeaway)

ASSUMPTIONS = [
    "Closed funnel: a visitor counted at a stage is also counted at every earlier stage (rows that break this are "
    "excluded at validation and listed in the Data tab).",
    "Counts are weekly totals of daily unique visitors. A person who visits on two days counts twice, and journeys that "
    "cross a week boundary are not linked.",
    "Stage to stage conversion = visitors at a stage / visitors at the previous stage. Drop off = the difference.",
    "Friction points are where the largest share of visitors leave. The counts show where, not why: every explanation "
    "below is a hypothesis until research or a randomized test supports it.",
]


def _switch_to_travel(ctx: AppContext) -> None:
    b = ctx.repo.brand_by_name("Harborlight Voyages (fictional)")
    if b:
        st.session_state["pending_brand_id"] = b["id"]


def render(ctx: AppContext) -> None:
    page_header('Booking journey', 'Where do visitors leave the booking journey, and for whom?')
    if ctx.brand is None:
        empty_state("Data is loading", "Reload the page in a moment.")
        return
    repo, bid = ctx.repo, ctx.brand["id"]
    saved = repo.list_analytics_datasets(bid, "journey")
    if not saved:
        if ctx.brand.get("measurement_profile") == "travel":
            empty_state("No journey data yet", "Load the travel case in Channel performance > More tools > Data, or upload a booking "
                                               "journey CSV there.", "Open channel performance", lambda: nav_go("GrowthPilot AI"), key="cj_go_gp")
        else:
            empty_state(f"No journey data for {ctx.brand['name']}",
                        "Upload a booking-journey CSV in Channel performance > More tools > Data. The cruise funnel lives in its own "
                        "workspace so it never mixes with this brand's data.")
            st.button("Switch to the travel case", on_click=_switch_to_travel, args=(ctx,), key="cj_switch")
        return
    t_funnel, t_paths = st.tabs(["Funnel", "Session paths"])
    with t_funnel:
        _funnel(ctx, saved)
    with t_paths:
        _session_paths(ctx)


def _funnel(ctx: AppContext, saved: list[dict]) -> None:
    bid = ctx.brand["id"]
    opts = {f"{d['name']} ({d['id']})": d for d in saved}
    ds = pick_one("Journey dataset", opts, key=f"cj_ds_{bid}")
    df = frame_for(ds)
    if df is None:
        st.error("This saved dataset no longer validates. Upload it again.")
        return

    weeks = sorted(df["week_start"].dt.date.unique())
    default_start = next((w for w in weeks if w.year == weeks[-1].year), weeks[0])
    with st.expander("Filters: weeks, channel, customer type and offer"):
        wr = st.select_slider("Weeks starting", options=weeks, value=(default_start, weeks[-1]), key=f"cj_wk_{ds['id']}",
                              format_func=lambda d: d.strftime("%d %b %Y"))
        f1, f2, f3 = st.columns(3)
        # Shared with the Channel performance filters (v0.5.0): one selection per dimension.
        chans = shared_multiselect(f1, "Channel", sorted(df["channel"].unique()), f"cj_ch_{ds['id']}", "channel")
        ctypes = shared_multiselect(f2, "Customer type", sorted(df["customer_type"].unique()), f"cj_ct_{ds['id']}",
                                    "customer_type")
        offs = shared_multiselect(f3, "Offer", sorted(df["offer_type"].unique()), f"cj_of_{ds['id']}", "offer_type")
    view = df[(df["week_start"].dt.date >= wr[0]) & (df["week_start"].dt.date <= wr[1]) & df["channel"].isin(chans)
              & df["customer_type"].isin(ctypes) & df["offer_type"].isin(offs)]
    if view.empty:
        empty_state("No rows match these filters", "Select at least one channel, customer type and offer.")
        return
    table = funnel.funnel_table(view)
    problems = funnel.validate_counts(funnel.stage_totals(view))
    if problems:
        for p in problems:
            st.error(p)
        return
    fr = funnel.friction_points(table)
    if fr:
        takeaway(f"The biggest leak is between {fr[0]['from']} and {fr[0]['to']}: "
                 f"{_fmt(fr[0]['drop_off_pct'], 'pct')} of the {fr[0]['entrants']:,} visitors who get there leave.")
    kpi_row([("Landing-page visitors", _fmt(table.iloc[0]["visitors"], "int"), "Visit level count (see assumptions)."),
             ("Completed bookings", _fmt(table.iloc[-1]["visitors"], "int"), None),
             ("Overall booking conversion", _fmt(funnel.overall_conversion(view), "pct"), "Complete booking / landing page."),
             ("Largest drop off", _fmt(fr[0]["drop_off_pct"], "pct") if fr else "n/a",
              f"Share of visitors lost between {fr[0]['from']} and {fr[0]['to']}." if fr else None)])
    fig = go.Figure(go.Funnel(y=table["stage"], x=table["visitors"], textinfo="value+percent previous",
                              marker=dict(color=[COLORS[0]] * len(table)), connector=dict(line=dict(color=PALETTE["line"]))))
    fig.update_layout(title="How many visitors reach each step?")
    st.plotly_chart(style(fig, 380), width="stretch")

    st.markdown("## Potential friction points")
    st.caption("Ranked by observed drop off. The explanations are hypotheses, not findings.")
    for i, f in enumerate(fr[:2], start=1):
        _friction_card(i, f)
    if len(fr) > 2:
        with st.expander(f"{len(fr) - 2} more friction points"):
            for i, f in enumerate(fr[2:], start=3):
                _friction_card(i, f)

    with st.expander("Details: drop off by step, the funnel table and download"):
        st.markdown(f"{source_badge(ds['source_label'])} <code>{ds['id']}</code>, {ds['row_count']:,} rows",
                    unsafe_allow_html=True)
        d = table.iloc[1:]
        fig = go.Figure(go.Bar(x=d["drop_off_pct"] * 100, y=d["stage"], orientation="h", marker_color=COLORS[1],
                               text=[_fmt(v, "pct") for v in d["drop_off_pct"]], textposition="outside"))
        top = float(d["drop_off_pct"].max() or 0) * 100
        fig.update_layout(title="Share lost before each step", xaxis_title="Drop off (%)", yaxis=dict(autorange="reversed"),
                          xaxis=dict(range=[0, max(top * 1.35, 10)]))
        st.plotly_chart(style(fig, 380), width="stretch")
        shown = table.drop(columns=["stage_key"]).astype({c: float for c in ("step_conversion", "drop_off", "drop_off_pct")})
        st.dataframe(shown, hide_index=True, width="stretch", column_config={
            "step": st.column_config.NumberColumn("Step", format="%d"), "stage": "Stage", "visitors": int_config("Visitors"),
            "step_conversion": pct_config("From previous stage"), "drop_off": int_config("Drop off (visitors)"),
            "drop_off_pct": pct_config("Drop off %"), "share_of_landing": pct_config("Share of landing")})
        export = table.drop(columns=["stage_key"])
        st.download_button("Download funnel table (CSV)", export.to_csv(index=False), file_name="booking_funnel.csv",
                           mime="text/csv", key="dl_funnel")

    with st.expander("Compare segments: where do the paths diverge?"):
        _segments(ds, view)
    _assumptions(ds, view, weeks)


def _friction_card(i: int, f: dict) -> None:
    with st.container(border=True):
        st.markdown(f"**{i}. {esc(f['from'])} → {esc(f['to'])}**: {_fmt(f['drop_off_pct'], 'pct')} of "
                    f"{f['entrants']:,} visitors leave ({f['drop_off']:,}) " + badge("warn", "Hypothesis"),
                    unsafe_allow_html=True)
        st.markdown(f"Possible explanation: {esc(f['hypothesis'])}  \nHow to test it: {esc(f['how_to_test'])}",
                    unsafe_allow_html=True)
        st.caption(f["evidence_status"])


def _segments(ds: dict, view) -> None:
    seg = st.radio("Compare by", ["customer_type", "channel", "offer_type"], horizontal=True, key=f"cj_seg_{ds['id']}",
                   format_func=lambda c: {"customer_type": "Customer type", "channel": "Channel", "offer_type": "Offer"}[c])
    by = funnel.step_conversion_by(view, seg)
    cfg = {seg: seg.replace("_", " ").capitalize(), "landing_page": int_config("Landing visitors"),
           "overall_conversion": pct_config("Overall conversion")}
    for k in funnel.JOURNEY_STAGES[1:]:
        cfg[f"to_{k}"] = pct_config(f"→ {funnel.STAGE_LABELS[k]}")
    st.dataframe(by, hide_index=True, width="stretch", column_config=cfg)
    fig = go.Figure()
    for i, (_, r) in enumerate(by.iterrows()):
        fig.add_scatter(x=[funnel.STAGE_LABELS[k] for k in funnel.JOURNEY_STAGES[1:]],
                        y=[(r[f"to_{k}"] or 0) * 100 for k in funnel.JOURNEY_STAGES[1:]], name=str(r[seg]),
                        mode="lines+markers", line=dict(color=COLORS[i % len(COLORS)]))
    fig.update_layout(title="Step conversion by segment: where do the paths diverge?", yaxis_title="Conversion from previous stage (%)")
    st.plotly_chart(style(fig, 360), width="stretch")
    st.caption("Segments are not randomly assigned. A lower step conversion for one segment is an association.")


def _assumptions(ds: dict, view, weeks) -> None:
    with st.expander("Assumptions and validation"):
        for a in ASSUMPTIONS:
            st.markdown(f"- {a}")
        v = ds["validation"]
        st.markdown(f"- Validation: {v['rows_used']:,} of {v['rows_in']:,} rows used; {v['rows_excluded']:,} excluded.")
        for w in v.get("warnings", []):
            st.markdown(f"  - {esc(w)}", unsafe_allow_html=True)
        st.markdown("- Stage counts in this selection never increase from one stage to the next (checked).")
        if (view["week_start"].dt.date == weeks[-1]).any():
            st.markdown("- The last week in the data may be partial.")


# ------------------------------------------------------------------ session paths, dwell and exits (v0.3.1)
def _session_paths(ctx: AppContext) -> None:
    from ..analytics import clickstream as cs
    repo, bid = ctx.repo, ctx.brand["id"]
    saved = repo.list_analytics_datasets(bid, "clickstream")
    with st.expander("Upload a session clickstream CSV (one row per page view)", expanded=not saved):
        st.caption("Required columns: " + ", ".join(cs.REQUIRED) + ". Optional: " + ", ".join(cs.OPTIONAL)
                   + ". Pages must be the six funnel stage keys. Dwell is recorded time on page, in seconds.")
        up = st.file_uploader("Clickstream CSV", type=["csv"], key=f"cs_up_{bid}")
        if up is not None and st.button("Validate and save", key=f"cs_save_{bid}"):
            text = up.getvalue().decode("utf-8", errors="replace")
            clean, rep = cs.validate_clickstream(text)
            for w in rep.warnings:
                st.warning(w)
            if clean is None:
                st.error(" ".join(rep.errors))
            else:
                did = repo.add_analytics_dataset(bid, "clickstream", up.name[:80], "user_upload", text, rep.to_dict(),
                                                 rep.rows_used)
                st.success(f"Saved {rep.rows_used:,} page views as {did}.")
                saved = repo.list_analytics_datasets(bid, "clickstream")
    if not saved:
        st.caption("No clickstream yet. The travel case includes a 2025 sample session file.")
        return
    opts = {f"{d['name']} ({d['id']})": d for d in saved}
    ds = pick_one("Clickstream dataset", opts, key=f"cs_ds_{bid}")
    df = frame_for(ds)
    if df is None:
        st.error("This saved clickstream no longer validates. Upload it again.")
        return
    seg_cols = [c for c in ("channel", "customer_type", "offer_type", "campaign_id") if c in df.columns]
    view = df
    with st.expander("Filter sessions"):
        c1, c2 = st.columns(2)
        dim = c1.selectbox("Filter by", ["(all sessions)"] + seg_cols, key=f"cs_dim_{bid}")
        if dim != "(all sessions)":
            val = c2.selectbox("Value", sorted(df[dim].unique()), key=f"cs_val_{bid}_{dim}")
            view = df[df[dim] == val]
    s = cs.summary(view)
    kpi_row([("Sessions", f"{s['sessions']:,}", None),
             ("Session completion", _fmt(s["completion_rate"], "pct"), "Sessions ending in Complete booking / sessions."),
             ("Sessions that went back", f"{s['sessions_with_back_navigation']:,}",
              "Sessions that revisited an earlier page, for example Compare cabins back to Browse itineraries."),
             ("Median session time", f"{s['median_session_seconds']:.0f} s", "Sum of recorded dwell per session.")])
    pt = cs.page_table(view)
    fig = go.Figure()
    fig.add_bar(x=pt["page_label"], y=pt["median_dwell_seconds"], name="Median time on page (s)", marker_color=COLORS[0])
    fig.add_scatter(x=pt["page_label"], y=pt["exit_rate"] * 100, name="Exit rate (%)", yaxis="y2", mode="lines+markers",
                    line=dict(color=COLORS[3]))
    fig.update_layout(title="Time on page and exit rate by page",
                      yaxis=dict(title="Seconds"), yaxis2=dict(title="Exit rate (%)", overlaying="y", side="right"))
    st.plotly_chart(style(fig, 320), width="stretch")
    with st.expander("Details: page table, common paths and page to page moves"):
        _path_details(cs, view, pt, ds)
    st.caption(cs.CAUSAL_NOTE)


def _path_details(cs, view, pt, ds: dict) -> None:
    st.markdown(source_badge(ds["source_label"]), unsafe_allow_html=True)
    st.dataframe(pt[["page_label", "views", "sessions", "median_dwell_seconds", "mean_dwell_seconds", "exits", "exit_rate"]],
                 hide_index=True, width="stretch", column_config={
                     "page_label": "Page", "views": int_config("Page views"), "sessions": int_config("Sessions"),
                     "median_dwell_seconds": st.column_config.NumberColumn("Median dwell (s)", format="%.0f"),
                     "mean_dwell_seconds": st.column_config.NumberColumn("Mean dwell (s)", format="%.0f"),
                     "exits": int_config("Exits"), "exit_rate": pct_config("Exit rate")})
    a, b = st.columns(2)
    with a:
        st.markdown("**Most common paths**")
        st.dataframe(cs.top_paths(view, 10), hide_index=True, width="stretch", column_config={
            "path": "Path", "sessions": int_config("Sessions"), "completed": int_config("Completed"),
            "share_of_sessions": pct_config("Share"), "completion_rate": pct_config("Completion")})
    with b:
        st.markdown("**Page to page moves**")
        st.dataframe(cs.transitions(view).head(10), hide_index=True, width="stretch", column_config={
            "page": "From", "next_page": "To", "transitions": int_config("Moves"), "direction": "Direction"})
    st.markdown("**Time on page: completed vs not completed sessions**")
    st.dataframe(cs.dwell_by_outcome(view).drop(columns="page"), hide_index=True, width="stretch")
