from __future__ import annotations

import pandas as pd
import streamlit as st

from .. import demo_data
from ..travel_data import TRAVEL_BRAND, TRAVEL_RESEARCH
from ..ai import services
from ..ai.client import AIError
from ..context import AppContext, go
from ..reporting import public_name, research_report_markdown
from ..research_io import parse_research_csv
from ..ui.components import (ai_badge, ai_unavailable, badge, category_label, empty_state, esc, evidence_badge,
                             kpi_row, loading_skeleton, note, page_header, pick_one, show_warnings, source_badge, takeaway)


def _sample_for(brand_name: str) -> tuple[str, str]:
    return TRAVEL_RESEARCH, "Traveller feedback for Harborlight Voyages"


def _tab_data(ctx: AppContext) -> None:
    repo, brand = ctx.repo, ctx.brand
    sample_name, sample_label = _sample_for(brand["name"])
    already = any(d["name"] == sample_label and d["source_label"] == "demo_fictional"
                  for d in repo.list_research_datasets(brand["id"]))
    if already:
        st.caption("The traveller feedback is already loaded, listed below.")
    if st.button(f"Load: {sample_label}", key=f"rs_demo_{brand['id']}"):
        if already:
            st.info("Already loaded. No duplicate was created.")
        else:
            rows, _ = parse_research_csv(demo_data.read_sample(sample_name))
            repo.add_research_dataset(brand["id"], sample_label, "demo_fictional", rows)
            st.rerun()

    datasets = repo.list_research_datasets(brand["id"])
    st.markdown("### Saved research")
    if not datasets:
        empty_state("No research yet", "Load the sample above, or upload your own file below.")
    for ds in datasets:
        with st.expander(f"{ds['name']}, {ds['row_count']} comments"):
            st.markdown(source_badge(ds["source_label"]) + f" <code>{esc(ds['id'])}</code>", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(ds["rows"]).head(50), width="stretch", hide_index=True)

    with st.expander("Upload your own research"):
        st.caption("One row per comment, in a 'text' column. Remove names and contact details first.")
        d1, d2 = st.columns(2)
        d1.download_button("Download CSV template", demo_data.read_sample(demo_data.RESEARCH_TEMPLATE),
                           file_name="research_template.csv", mime="text/csv", key="dl_rt")
        d2.download_button("Download sample", demo_data.read_sample(sample_name), file_name=sample_name,
                           mime="text/csv", key="dl_rs")
        up = st.file_uploader("Upload research CSV", type=["csv"], key=f"rs_up_{brand['id']}")
        name = st.text_input("Dataset name", value="", placeholder="e.g. Survey after booking, March",
                             key=f"rs_name_{brand['id']}")
        if st.button("Save uploaded research", type="primary", disabled=up is None, key=f"rs_save_{brand['id']}"):
            try:
                rows, warns = parse_research_csv(up.getvalue().decode("utf-8-sig", errors="replace"))
            except ValueError as exc:
                st.error(str(exc))
            else:
                repo.add_research_dataset(brand["id"], name.strip() or up.name, "user_upload", rows)
                show_warnings(warns)
                st.success(f"Saved {len(rows)} rows. Open the Insights tab to analyse them.")


def _run_engine(ctx: AppContext, dataset: dict) -> None:
    repo, brand = ctx.repo, ctx.brand
    with loading_skeleton("Analysing your research", blocks=3):
        try:
            res = services.synthesize_research(ctx.ai, brand, dataset["rows"])
        except (AIError, ValueError) as exc:
            st.session_state["cm_error"] = str(exc)
            return
    data = res.data
    ids = repo.add_insights(brand["id"], dataset["id"], [i.model_dump() for i in data.insights], res.source)
    repo.save_report(brand["id"], dataset["id"], {
        "executive_summary": data.executive_summary, "limitations": data.limitations, "next_steps": data.next_steps},
        res.source)
    st.session_state["cm_warnings"] = res.warnings
    st.session_state.pop("cm_error", None)
    st.session_state["cm_last_count"] = len(ids)


def _set_status(repo, insight_id: str, brand_id: str, status: str, key: str) -> None:
    statement = st.session_state.get(key)
    repo.update_insight(insight_id, brand_id, statement=statement, status=status)


def _tab_insights(ctx: AppContext) -> None:
    repo, brand, ai = ctx.repo, ctx.brand, ctx.ai
    datasets = repo.list_research_datasets(brand["id"])
    if not datasets:
        empty_state("Add research first", "The insight engine needs customer data to analyse.")
        return
    options = {f"{d['name']} ({d['row_count']} rows, {d['id']})": d for d in datasets}
    dataset = pick_one("Dataset to analyse", options, key=f"cm_ds_{brand['id']}")
    st.markdown(f"{source_badge(dataset['source_label'])} <span class='mi-sub'>{esc(dataset['name'])}, "
                f"{dataset['row_count']} comments</span>", unsafe_allow_html=True)
    disabled = ai_unavailable(ai)
    if st.button("Run insight engine", type="primary", disabled=disabled, key=f"cm_run_{brand['id']}"):
        _run_engine(ctx, dataset)
    if st.session_state.get("cm_error"):
        st.error(st.session_state["cm_error"])
    if st.session_state.get("cm_warnings"):
        show_warnings(st.session_state["cm_warnings"])
    if st.session_state.get("cm_last_count"):
        st.success(f"{st.session_state.pop('cm_last_count')} new insights are waiting for your review below.")

    insights = repo.list_insights(brand["id"], dataset_id=dataset["id"])
    if not insights:
        empty_state("No insights for this dataset yet", "Run the insight engine to generate proposals for review.")
        return
    counts = {s: sum(1 for i in insights if i["status"] == s) for s in ("proposed", "approved", "rejected")}
    takeaway("Approve the insights you trust. Only approved insights move on to the campaign plan."
             if not counts["approved"] else
             f"{counts['approved']} approved. Continue to the campaign plan, or keep reviewing.")
    kpi_row([("Awaiting review", str(counts["proposed"]), None), ("Approved", str(counts["approved"]), None),
             ("Rejected", str(counts["rejected"]), None)])
    show = st.radio("Show", ["proposed", "approved", "rejected", "all"], horizontal=True, key=f"cm_filter_{brand['id']}")
    rows_by_ref = {r["ref"]: r for r in dataset["rows"]}
    for ins in insights:
        if show != "all" and ins["status"] != show:
            continue
        with st.container(border=True):
            st.markdown(f'{evidence_badge(ins["evidence_type"])}{ai_badge(ins["ai_source"], ins["status"])}'
                        f'<span class="mi-sub">{esc(category_label(ins["category"]))}, confidence {esc(ins["confidence"])}'
                        f'</span>', unsafe_allow_html=True)
            key = f"ins_txt_{ins['id']}"
            st.text_area("Statement (edit before approving if needed)", value=ins["statement"], key=key, height=80,
                         label_visibility="collapsed")
            if ins["evidence_refs"]:
                with st.expander(f"Evidence ({len(ins['evidence_refs'])} row(s))"):
                    for ref in ins["evidence_refs"]:
                        row = rows_by_ref.get(ref)
                        if row:
                            st.markdown(f'<div class="mi-quote"><strong>{esc(ref)}</strong>: {esc(row["text"])}</div>',
                                        unsafe_allow_html=True)
            elif ins["evidence_type"] != "evidence":
                st.caption("No supporting rows. Test it before relying on it.")
            if ins["statement"] != ins["original_statement"]:
                st.caption("Edited by you.")
            b1, b2, b3, _ = st.columns([1, 1, 1, 3])
            if ins["status"] != "approved":
                b1.button("Approve", key=f"ap_{ins['id']}", type="primary",
                          on_click=_set_status, args=(repo, ins["id"], brand["id"], "approved", key))
            if ins["status"] != "rejected":
                b2.button("Reject", key=f"rj_{ins['id']}",
                          on_click=_set_status, args=(repo, ins["id"], brand["id"], "rejected", key))
            if ins["status"] != "proposed":
                b3.button("Back to review", key=f"rv_{ins['id']}",
                          on_click=_set_status, args=(repo, ins["id"], brand["id"], "proposed", key))
    if counts["approved"]:
        st.button("Continue to the campaign plan", type="primary", on_click=go, args=("CampaignCraft AI",), key="cm_to_cc")


def _tab_report(ctx: AppContext) -> None:
    repo, brand = ctx.repo, ctx.brand
    report = repo.latest_report(brand["id"])
    if not report:
        empty_state("No report yet", "Run the insight engine to create the first research report.")
        return
    dataset = repo.get_research_dataset(report["dataset_id"], brand["id"]) if report["dataset_id"] else None
    insights = [i for i in repo.list_insights(brand["id"], dataset_id=report["dataset_id"]) if i["status"] != "rejected"]
    full = services.build_report(report["content"], insights, dataset["rows"] if dataset else [])
    st.markdown(ai_badge(report["ai_source"]) + (source_badge(dataset["source_label"]) if dataset else ""), unsafe_allow_html=True)
    md = research_report_markdown(brand, full)
    st.download_button("Download report (Markdown)", md, file_name=f"{public_name(brand['name'])}_research_report.md", key="dl_rr")
    st.markdown(md)


def render(ctx: AppContext) -> None:
    page_header('Customer research', 'What do travellers say they need, and what gets in their way?')
    if ctx.brand is None:
        empty_state("Data is loading", "Reload the page in a moment.")
        return
    t1, t2, t3 = st.tabs(["Insights", "Research data", "Report"])
    with t1:
        _tab_insights(ctx)
    with t2:
        _tab_data(ctx)
    with t3:
        _tab_report(ctx)
