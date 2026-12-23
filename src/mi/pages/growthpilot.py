from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go_
import streamlit as st

from .. import demo_data
from ..ai import services
from ..ai.client import AIError
from ..ai.sanitize import safe_export_frame
from ..analytics import kpis
from ..analytics.validation import DATA_GRANULARITY_NOTE, validate_performance_csv
from ..context import AppContext, go
from ..ui.components import (ai_badge, ai_unavailable, badge, empty_state, esc, kpi_row, loading_skeleton, note,
                             page_header, pick_one, show_warnings, source_badge, takeaway)
from ..ui.theme import CHART_COLORS, FONT_FAMILY, PALETTE
from . import gp_analytics

PERCENT_COLS = {"ctr", "conversion_rate"}
TABLE_CONFIG = {
    "revenue": st.column_config.NumberColumn("Revenue", format="$%.2f"),
    "spend": st.column_config.NumberColumn("Spend", format="$%.2f"),
    "orders": st.column_config.NumberColumn("Orders", format="%d"),
    "impressions": st.column_config.NumberColumn("Impressions", format="%d"),
    "clicks": st.column_config.NumberColumn("Clicks", format="%d"),
    "sessions": st.column_config.NumberColumn("Sessions", format="%d"),
    "ctr": st.column_config.NumberColumn("CTR", format="percent"),
    "conversion_rate": st.column_config.NumberColumn("Conv. rate", format="percent"),
    "aov": st.column_config.NumberColumn("AOV", format="$%.2f"),
    "cpa": st.column_config.NumberColumn("Cost per order", format="$%.2f"),
    "revenue_to_spend": st.column_config.NumberColumn("Revenue / spend", format="%.2fx"),
    "roas_paid": st.column_config.NumberColumn("ROAS (ads only)", format="%.2fx"),
    "channel": "Channel", "campaign_id": "Campaign", "channels": "Channels",
}


def _style(fig: go_.Figure, height: int = 340) -> go_.Figure:
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=48, b=8), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family=FONT_FAMILY, size=12, color=PALETTE["ink"]),
                      legend=dict(orientation="h", yanchor="top", y=-0.12, x=0), title_font=dict(size=14, color=PALETTE["plum"]),
                      colorway=CHART_COLORS)
    fig.update_xaxes(gridcolor=PALETTE["grid"], zeroline=False, linecolor=PALETTE["line"], tickfont=dict(color=PALETTE["muted"]))
    fig.update_yaxes(gridcolor=PALETTE["grid"], zeroline=False, linecolor=PALETTE["line"], tickfont=dict(color=PALETTE["muted"]))
    return fig


def _show_validation(rep) -> None:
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
    if rep.is_usable and not rep.errors:
        st.success("Validation passed. Excluded rows (if any) are listed above and are not part of any KPI.")


# ----------------------------------------------------------------------- Data
def _tab_data(ctx: AppContext) -> None:
    repo, brand = ctx.repo, ctx.brand
    st.caption("The Harborlight Voyages data is already loaded. Upload your own campaign file in the same format, or "
               "see how validation handles a flawed file. " + DATA_GRANULARITY_NOTE)
    d2, d3 = st.columns(2)
    d2.download_button("Flawed sample (shows validation)", demo_data.read_sample(demo_data.FLAWED_PERF),
                       file_name=demo_data.FLAWED_PERF, mime="text/csv", key="dl_flawed")
    d3.download_button("Data dictionary", demo_data.read_sample(demo_data.DATA_DICT),
                       file_name=demo_data.DATA_DICT, mime="text/csv", key="dl_dict")

    mode = st.radio("Data source", ["Upload CSV", "Flawed sample (shows validation)"],
                    horizontal=True, key=f"gp_mode_{brand['id']}")
    text = label = default_name = None
    if mode == "Upload CSV":
        up = st.file_uploader("Upload performance CSV", type=["csv"], key=f"gp_up_{brand['id']}")
        if up is not None:
            text, label, default_name = up.getvalue().decode("utf-8-sig", errors="replace"), "user_upload", up.name
        else:
            empty_state("No file selected", "Upload a CSV with the required columns, or use one of the samples above.")
    else:
        text, label, default_name = demo_data.read_sample(demo_data.FLAWED_PERF), "demo_synthetic", "Flawed sample (shows validation)"
        st.markdown(badge("warn", "Intentionally flawed sample"), unsafe_allow_html=True)

    if text:
        clean, rep = validate_performance_csv(text)
        _show_validation(rep)
        if rep.is_usable:
            campaigns = repo.list_campaigns(brand["id"])
            exps = repo.list_experiments(brand["id"])
            camp_opts = {"None": None} | {f"{c['name']} ({c['id']})": c["id"] for c in campaigns}
            exp_opts = {"None": None} | {f"{e['title']} ({e['id']})": e["id"] for e in exps}
            l1, l2 = st.columns(2)
            camp_id = camp_opts[l1.selectbox("Link to campaign (optional)", list(camp_opts), key=f"gp_lc_{brand['id']}")]
            exp_id = exp_opts[l2.selectbox("Link to experiment (optional)", list(exp_opts), key=f"gp_le_{brand['id']}")]
            name = st.text_input("Dataset name", value=default_name, key=f"gp_nm_{brand['id']}_{mode}")
            if st.button("Save dataset for analysis", type="primary", key=f"gp_save_{brand['id']}"):
                pid = repo.add_perf_dataset(brand["id"], name.strip() or default_name, label, text, rep.to_dict(),
                                            rep.rows_used, camp_id, exp_id)
                st.success(f"Saved as {pid}. Open the Channels tab to explore it.")

    st.markdown("#### Saved datasets")
    saved = repo.list_perf_datasets(brand["id"])
    if not saved:
        empty_state("No performance data yet", "Save a validated dataset above to use the dashboard and analyst.")
    for ds in saved:
        st.markdown(f'{source_badge(ds["source_label"])} **{esc(ds["name"])}**, {ds["row_count"]:,} usable rows, '
                    f'<code>{ds["id"]}</code>' + (f', campaign <code>{ds["campaign_id"]}</code>' if ds["campaign_id"] else "")
                    + (f', experiment <code>{ds["experiment_id"]}</code>' if ds["experiment_id"] else ""), unsafe_allow_html=True)
    st.markdown("---")
    gp_analytics.data_section(ctx)


# ------------------------------------------------------------------ Dashboard
@st.cache_data(show_spinner=False, max_entries=24)
def _validated(dataset_id: str, _csv_text: str) -> pd.DataFrame | None:
    """Saved datasets are immutable, so the ID is a safe cache key (avoids revalidating large files on every rerun)."""
    return validate_performance_csv(_csv_text)[0]


def _tab_dashboard(ctx: AppContext) -> None:
    repo, brand = ctx.repo, ctx.brand
    saved = repo.list_perf_datasets(brand["id"])
    st.session_state.pop("gp_view", None)
    if not saved:
        empty_state("No data to chart", "Save a dataset in the Data tab first.")
        return
    opts = {f"{d['name']} ({d['id']})": d for d in saved}
    ds = pick_one("Dataset", opts, key=f"gp_ds_{brand['id']}")
    df = _validated(ds["id"], ds["csv_text"])
    if df is None:
        st.error("This saved dataset no longer validates. Upload it again in the Data tab.")
        return

    all_channels = sorted(df["channel"].unique())
    dmin, dmax = df["date"].min().date(), df["date"].max().date()
    with st.expander("Filters: dates, channels and where ROAS applies"):
        f1, f2 = st.columns(2)
        dates = f1.date_input("Date range", value=(dmin, dmax), min_value=dmin, max_value=dmax, key=f"gp_dt_{ds['id']}")
        chans = f2.multiselect("Channels", all_channels, default=all_channels, key=f"gp_ch_{ds['id']}")
        in_range = [c for c in all_channels if c in chans]
        roas_ch = st.multiselect("Channels where ROAS is valid (revenue attributed to advertising spend)",
                                 in_range, default=sorted(kpis.default_roas_channels(in_range)), key=f"gp_roas_{ds['id']}",
                                 help="Email, organic and direct channels usually lack comparable ad attribution, so they "
                                      "are excluded by default. Change this if your data attributes ad revenue differently.")
    if not (isinstance(dates, (list, tuple)) and len(dates) == 2):
        st.info("Select both a start and an end date.")
        return
    mask = (df["date"].dt.date >= dates[0]) & (df["date"].dt.date <= dates[1]) & df["channel"].isin(chans)
    view = df[mask]
    if view.empty:
        empty_state("No rows match these filters", "Widen the date range or select more channels.")
        return
    roas_set = set(roas_ch) & set(view["channel"].unique())
    k = kpis.compute_kpis(view, roas_set)
    ch = kpis.by_channel(view, roas_set)
    top = ch.sort_values("revenue", ascending=False).iloc[0]
    takeaway(f"{top['channel']} brings the most revenue: {kpis.fmt(top['revenue'] / k['revenue'], 'pct')} of the total "
             f"from {dates[0]:%b %Y} to {dates[1]:%b %Y}. ROAS here is last touch attribution, not incremental impact.")
    kpi_row([
        ("Revenue", kpis.fmt(k["revenue"], "currency"), "Attributed revenue in the selected rows."),
        ("Spend", kpis.fmt(k["spend"], "currency"), None),
        ("Conversion rate", kpis.fmt(k["conversion_rate"], "pct"), "Orders divided by sessions."),
        ("ROAS (ads only)", kpis.fmt(k["roas_paid"], "ratio"), "Attributed revenue per ad dollar in the channels where ROAS applies. Not profit; not causal."),
    ])
    fig = go_.Figure()
    fig.add_bar(name="Revenue", x=ch["channel"], y=ch["revenue"], marker_color=CHART_COLORS[0])
    fig.add_bar(name="Spend", x=ch["channel"], y=ch["spend"], marker_color=CHART_COLORS[2])
    fig.update_layout(barmode="group", title="Where does revenue come from, and what does it cost?", yaxis_title="USD")
    st.plotly_chart(_style(fig), width="stretch")

    with st.expander("Details: more figures, charts, tables, data quality and export"):
        st.markdown(source_badge(ds["source_label"]), unsafe_allow_html=True)
        if ds["validation"]["rows_excluded"]:
            st.warning(f"{ds['validation']['rows_excluded']} row(s) were excluded at validation. See data quality warnings below.")
        kpi_row([
            ("Orders", kpis.fmt(k["orders"], "int"), None),
            ("Average order value", kpis.fmt(k["aov"], "currency"), "Revenue divided by orders."),
            ("Cost per order", kpis.fmt(k["cpa"], "currency"), "Spend divided by orders. Not a full CAC."),
            ("Revenue / spend", kpis.fmt(k["revenue_to_spend"], "ratio"), "All revenue divided by all spend. Descriptive, not profit."),
        ])
        if k["marketing_cost_per_new_customer"] is not None:
            st.caption(f"Marketing cost per new customer: {kpis.fmt(k['marketing_cost_per_new_customer'], 'currency')} (spend only, not full CAC).")
        _dashboard_details(ds, view, ch, roas_set, dates, chans)


def _dashboard_details(ds: dict, view: pd.DataFrame, ch: pd.DataFrame, roas_set: set, dates, chans) -> None:
    fig = go_.Figure(go_.Bar(x=ch["channel"], y=ch["conversion_rate"] * 100, marker_color=CHART_COLORS[1]))
    fig.update_layout(title="Which channels turn visits into orders?", yaxis_title="Conversion rate (%)")
    st.plotly_chart(_style(fig), width="stretch")
    c3, c4 = st.columns(2)
    with c3:
        paid = ch[ch["roas_paid"].notna()]
        if paid.empty:
            st.caption("No channels where ROAS applies have spend in this selection.")
        else:
            fig = go_.Figure(go_.Bar(x=paid["channel"], y=paid["roas_paid"], marker_color=CHART_COLORS[3]))
            fig.add_hline(y=1, line_dash="dot", line_color=PALETTE["muted"])
            fig.update_layout(title="Attributed revenue per ad dollar (not profit)", yaxis_title="ROAS (x)")
            st.plotly_chart(_style(fig), width="stretch")
            st.caption("Dotted line: revenue equals ad spend (1.0x).")
    with c4:
        tr = kpis.trend(view, "W")
        fig = go_.Figure()
        fig.add_scatter(x=tr["period"], y=tr["revenue"], name="Revenue", mode="lines+markers", line=dict(color=CHART_COLORS[0]))
        fig.add_scatter(x=tr["period"], y=tr["spend"], name="Spend", mode="lines+markers", line=dict(color=CHART_COLORS[2]))
        fig.update_layout(title="Weekly revenue and spend", yaxis_title="USD")
        st.plotly_chart(_style(fig), width="stretch")
        st.caption("Weeks start Monday. First and last weeks may be partial.")

    st.markdown("#### Campaign performance")
    camp = kpis.by_campaign(view, roas_set)
    st.dataframe(camp, width="stretch", hide_index=True, column_config=TABLE_CONFIG)
    st.markdown("#### Channel table")
    st.dataframe(ch, width="stretch", hide_index=True, column_config=TABLE_CONFIG)

    st.markdown("#### Data quality warnings")
    v = ds["validation"]
    if not (v["warnings"] or v["channel_merges"]):
        st.caption("No data quality issues were recorded for this dataset.")
    for w in v["warnings"]:
        st.warning(w)

    st.markdown("#### Export")
    facts = kpis.build_facts(view, roas_channels=roas_set)
    summary = pd.concat([ch.assign(level="channel").rename(columns={"channel": "name"}),
                         camp.drop(columns=["channels"]).assign(level="campaign").rename(columns={"campaign_id": "name"})])
    e1, e2 = st.columns(2)
    e1.download_button("Download KPI tables (CSV)", safe_export_frame(summary).to_csv(index=False),
                       file_name="kpi_summary.csv", mime="text/csv", key="dl_kpi")
    md = ["# KPI summary", f"Dataset: {ds['name']} ({ds['id']}); {dates[0]} to {dates[1]}; channels: {', '.join(chans)}", ""]
    md += [f"- {f['label']}: {f['display']}" for fid, f in facts.items() if fid.startswith("overall.")]
    e2.download_button("Download summary (Markdown)", "\n".join(md), file_name="kpi_summary.md", key="dl_kpi_md")

    st.session_state["gp_view"] = {"dataset": ds, "filters": {"start": str(dates[0]), "end": str(dates[1]), "channels": chans,
                                                            "roas_channels": sorted(roas_set)}, "facts": facts}


# ----------------------------------------------------------------- AI analyst
def _render_analysis(a: dict, facts: dict, grounding: dict) -> None:
    def r(text: str) -> str:
        return kpis.render_with_facts(text, facts)[0]

    def bullets(items: list[str]) -> None:
        if not items:
            st.caption("None provided.")
        for t in items:
            st.markdown(f"- {r(t)}")

    st.markdown("#### 1. Executive summary")
    st.markdown(r(a["executive_summary"]))
    st.markdown("#### 2. Key observations")
    bullets(a["key_observations"])
    st.markdown("#### 3. Supporting evidence (verified values)")
    used = [f for f in grounding.get("used_fact_ids", []) if f in facts]
    if used:
        st.dataframe(pd.DataFrame([{"Fact ID": f, "Metric": facts[f]["label"], "Value": facts[f]["display"]} for f in used]),
                     width="stretch", hide_index=True)
    else:
        st.caption("No fact IDs were cited.")
    st.markdown("#### 4. Business implications")
    bullets(a["business_implications"])
    st.markdown("#### 5. Possible explanations (hypotheses to test, not conclusions)")
    bullets(a["possible_explanations"])
    st.markdown("#### 6. Missing information")
    bullets(a["missing_information"])
    st.markdown("#### 7. Recommended investigations")
    bullets(a["recommended_investigations"])
    st.markdown("#### 8. Measurable next actions")
    for act in a["next_actions"]:
        design = "randomized A/B test" if act["suggested_design"] == "randomized_ab" else "observational comparison"
        st.markdown(f"- **{r(act['action'])}**  \nHypothesis: {r(act['hypothesis'])}  \nMetric: {act['success_metric']}. "
                    f"Success criterion: {r(act['success_criterion'])}. Suggested design: {design}")
    st.markdown("#### 9. Limitations and uncertainties")
    bullets(a["limitations"])
    if grounding.get("untraced_numbers"):
        st.warning("Numbers that are not tied to calculated data were found in these statements. Do not rely on them:")
        for u in grounding["untraced_numbers"]:
            st.markdown(f"- `{', '.join(u['numbers'])}` in {u['field']}: {esc(u['text'])}", unsafe_allow_html=True)


def _tab_analyst(ctx: AppContext) -> None:
    repo, brand, ai = ctx.repo, ctx.brand, ctx.ai
    view = st.session_state.get("gp_view")
    st.caption("Uses only verified KPIs and flags any number it writes itself. It cannot prove cause.")
    mode = st.radio("What should the analyst use?", ["Dashboard selection (campaign KPIs)",
                    "Analytics summary (YoY, customers, offers, funnel, experiments, model)"],
                    horizontal=True, key=f"gp_amode_{brand['id']}")
    if mode.startswith("Analytics"):
        gp_analytics.briefing_section(ctx)
        return
    if not view:
        empty_state("Open the Dashboard first", "The analyst uses the data and filters chosen there.")
    else:
        ds, f = view["dataset"], view["filters"]
        st.markdown(f"Scope: **{esc(ds['name'])}**, {f['start']} to {f['end']}, {len(f['channels'])} channel(s), "
                    f"{len(view['facts'])} verified facts.", unsafe_allow_html=True)
        notes = st.text_area("Context the analyst should know (promotions, pricing changes, items out of stock, audience changes)",
                             height=80, key=f"gp_notes_{brand['id']}")
        objective = st.text_input("Objective for this analysis", value=brand["objectives"], key=f"gp_obj_{brand['id']}")
        if st.button("Generate analysis", type="primary", disabled=ai_unavailable(ai), key=f"gp_gen_{brand['id']}"):
            with loading_skeleton("Analysing verified KPIs", blocks=2):
                try:
                    res = services.analyze_performance(ai, brand, view["facts"], notes, objective)
                except (AIError, ValueError) as exc:
                    st.error(str(exc))
                else:
                    st.session_state["gp_result"] = {
                        "analysis": res.data.model_dump(), "facts": view["facts"], "source": res.source,
                        "grounding": res.extra["grounding"].to_dict(), "warnings": res.warnings,
                        "dataset_id": ds["id"], "campaign_id": ds["campaign_id"], "experiment_id": ds["experiment_id"],
                        "filters": f, "saved_id": None}
    result = st.session_state.get("gp_result")
    if result:
        st.markdown("---")
        st.markdown(ai_badge(result["source"]) + (badge("warn", "Not saved yet") if not result["saved_id"] else
                    badge("approved", f"Saved as {result['saved_id']}")), unsafe_allow_html=True)
        show_warnings(result["warnings"])
        _render_analysis(result["analysis"], result["facts"], result["grounding"])
        if not result["saved_id"]:
            if st.button("Save this analysis", type="primary", key="gp_save_analysis"):
                aid = repo.save_analysis(brand["id"], result["dataset_id"], result["facts"], result["analysis"],
                                         result["grounding"], result["source"], result["filters"],
                                         result["campaign_id"], result["experiment_id"])
                result["saved_id"] = aid
                st.rerun()
        else:
            st.button("Plan experiments from this analysis", on_click=lambda: st.session_state.update(
                gp_focus_analysis=result["saved_id"]), key="gp_to_opps")


# ----------------------------------------------------- Opportunities & learnings
def _tab_opportunities(ctx: AppContext) -> None:
    repo, brand = ctx.repo, ctx.brand
    analyses = repo.list_analyses(brand["id"])
    st.markdown("#### Growth opportunity planner")
    if not analyses:
        empty_state("No saved analyses", "Generate and save an analysis in the AI analyst tab to plan experiments from it.")
        return
    opts = {f"{a['id']} ({a['created_at']}, {a['ai_source']})": a for a in analyses}
    labels = list(opts)
    focus = st.session_state.get("gp_focus_analysis")
    idx = next((i for i, a in enumerate(analyses) if a["id"] == focus), 0)
    a = opts[st.selectbox("Saved analysis", labels, index=idx, key=f"gp_an_{brand['id']}")]
    facts, an = a["facts"], a["analysis"]
    st.markdown(ai_badge(a["ai_source"]), unsafe_allow_html=True)
    for n, act in enumerate(an["next_actions"]):
        rendered = kpis.render_with_facts(act["action"], facts)[0]
        with st.container(border=True):
            st.markdown(f"**{esc(rendered)}**", unsafe_allow_html=True)
            st.caption(f"Hypothesis: {kpis.render_with_facts(act['hypothesis'], facts)[0]}")
            st.button("Convert to experiment plan", key=f"cv_{a['id']}_{n}",
                      on_click=lambda aid=a["id"], i=n: st.session_state.update(gp_convert=(aid, i)))
    conv = st.session_state.get("gp_convert")
    if conv and conv[0] == a["id"]:
        n = conv[1]
        pre = services.experiment_fields_from_action(an["next_actions"][n], facts)
        st.markdown("#### Review and save the experiment plan")
        note(services.causal_language_note(pre["design_type"]))
        campaigns = repo.list_campaigns(brand["id"])
        camp_opts = {"Not linked to a campaign": None} | {f"{c['name']} ({c['id']})": c["id"] for c in campaigns}
        with st.form(f"conv_form_{a['id']}_{n}"):
            title = st.text_input("Title", value=pre["title"])
            hyp = st.text_area("Hypothesis", value=pre["hypothesis"], height=70)
            control = st.text_input("Control or comparison", value=pre["control_concept"])
            alt = st.text_input("Alternative", value=pre["alternative_concept"])
            design = st.radio("Design", ["observational", "randomized_ab"], index=["observational", "randomized_ab"].index(pre["design_type"]),
                              horizontal=True)
            kpi = st.text_input("Primary KPI", value=pre["primary_kpi"])
            guard = st.text_input("Guardrail metrics", value=pre["guardrail_metrics"])
            method = st.text_area("Measurement method", value=pre["measurement_method"], height=70)
            period = st.text_input("Observation period", value=pre["observation_period"], placeholder="e.g. 14 days")
            learn = st.text_area("Expected learning", value=pre["expected_learning"], height=60)
            camp_label = st.selectbox("Link to campaign (optional)", list(camp_opts))
            ok = st.form_submit_button("Save experiment plan", type="primary")
        if ok:
            fields = dict(title=title, hypothesis=hyp, control_concept=control, alternative_concept=alt, design_type=design,
                          primary_kpi=kpi, guardrail_metrics=guard, measurement_method=method, observation_period=period,
                          expected_learning=learn, status="planned")
            show_warnings(services.experiment_warnings(fields))
            if not hyp.strip():
                st.error("An experiment needs a hypothesis.")
            else:
                eid = repo.create_experiment(brand["id"], campaign_id=camp_opts[camp_label], origin="growth_pilot",
                                             source_analysis_id=a["id"], **fields)
                st.session_state.pop("gp_convert", None)
                st.success(f"Saved experiment {eid}. It is now visible in Campaign plan (as planning context) and Experiments.")
                st.button("Open Campaign plan", on_click=go, args=("CampaignCraft AI",), key="gp_opp_cc")

    st.markdown("#### Save a learning you have reviewed")
    note("Your conclusion, in your own words. Saved learnings feed future briefs.")
    exps = repo.list_experiments(brand["id"])
    exp_opts = {"None": None} | {f"{e['title']} ({e['id']})": e["id"] for e in exps}
    with st.form(f"learn_form_{brand['id']}"):
        text = st.text_area("Learning", height=90, placeholder="e.g. Email converts best for returning customers; test an offer for new customers before shifting budget.")
        exp_label = st.selectbox("Related experiment (optional)", list(exp_opts))
        saved = st.form_submit_button("Save learning", type="primary")
    if saved:
        try:
            repo.add_learning(brand["id"], text, analysis_id=a["id"], experiment_id=exp_opts[exp_label], campaign_id=a["campaign_id"])
            st.success(f"Learning saved to {brand['name'].replace(' (fictional)', '')}.")
        except ValueError as exc:
            st.error(str(exc))
    learnings = repo.list_learnings(brand["id"])
    if learnings:
        st.markdown("#### Brand learnings")
        for l in learnings:
            st.markdown(f"- {esc(l['text'])} <code>{l['id']}</code>" + (f" (analysis <code>{l['analysis_id']}</code>)" if l["analysis_id"] else ""),
                        unsafe_allow_html=True)


def render(ctx: AppContext) -> None:
    page_header('Channel performance', 'Which channels and offers bring bookings and revenue, compared with last year?')
    if ctx.brand is None:
        empty_state("Data is loading", "Reload the page in a moment.")
        return
    # Channels must render before More: the AI analyst reads the dashboard selection from this run.
    tabs = st.tabs(["Year over year", "Channels", "Customers", "Offers", "More tools"])
    with tabs[0]:
        gp_analytics.tab_yoy(ctx)
    with tabs[1]:
        _tab_dashboard(ctx)
    with tabs[2]:
        gp_analytics.tab_customers(ctx)
    with tabs[3]:
        gp_analytics.tab_offers(ctx)
    with tabs[4]:
        st.caption("Optional tools. The walkthrough does not need them.")
        with st.expander("Response model (exploratory)"):
            gp_analytics.tab_model(ctx)
        with st.expander("AI analyst"):
            _tab_analyst(ctx)
        with st.expander("Opportunities and learnings"):
            _tab_opportunities(ctx)
        with st.expander("Data: upload your own files, or see validation"):
            _tab_data(ctx)
