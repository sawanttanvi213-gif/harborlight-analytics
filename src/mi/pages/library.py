from __future__ import annotations

import pandas as pd
import streamlit as st

from ..ai import services
from ..context import AppContext
from ..ui.components import badge, empty_state, esc, page_header
from . import library_design, library_results

STATUSES = ["planned", "running", "completed", "abandoned"]


def render(ctx: AppContext) -> None:
    page_header('Experiments', 'Did the tested change work, and how sure are we?')
    t2, t1, t0 = st.tabs(["Results and decision", "Plans", "Sample size"])
    with t1:
        _tab_plans(ctx)
    with t0:
        library_design.render_design(ctx)
    with t2:
        library_results.render_results(ctx)


def _tab_plans(ctx: AppContext) -> None:
    repo = ctx.repo
    exps = repo.list_experiments()
    if not exps:
        empty_state("No experiments yet", "Plan one in Campaign plan, or convert an analyst recommendation in Channel performance.")
        return
    with st.expander("Filters: status, design and origin"):
        f2, f3, f4 = st.columns(3)
        status_f = f2.selectbox("Status", ["All"] + STATUSES, key="lib_status")
        design_f = f3.selectbox("Design", ["All", "randomized_ab", "observational"], key="lib_design")
        origin_f = f4.selectbox("Origin", ["All", "campaign", "growth_pilot"], key="lib_origin")
    rows = []
    for e in exps:
        if status_f != "All" and e["status"] != status_f:
            continue
        if design_f != "All" and e["design_type"] != design_f:
            continue
        if origin_f != "All" and e["origin"] != origin_f:
            continue
        rows.append({"Title": e["title"], "Design": e["design_type"].replace("_", " "), "Status": e["status"],
                     "Primary KPI": e["primary_kpi"], "ID": e["id"]})
    if not rows:
        empty_state("Nothing matches these filters", "Clear a filter to see more experiments.")
        return
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    by_id = {e["id"]: e for e in exps}
    for r in rows:
        e = by_id[r["ID"]]
        with st.expander(f"{e['title']} ({e['id']})"):
            st.markdown(badge("real" if e["design_type"] == "randomized_ab" else "warn",
                              "Randomized A/B test" if e["design_type"] == "randomized_ab" else "Observational comparison"),
                        unsafe_allow_html=True)
            st.markdown(f"**Hypothesis:** {esc(e['hypothesis'])}  \n**Control:** {esc(e['control_concept'])}  \n"
                        f"**Alternative:** {esc(e['alternative_concept'])}  \n**Primary KPI:** {esc(e['primary_kpi'])}  \n"
                        f"**Guardrails:** {esc(e['guardrail_metrics'])}  \n**Measurement:** {esc(e['measurement_method'])}  \n"
                        f"**Observation period:** {esc(e['observation_period'])}  \n**Expected learning:** {esc(e['expected_learning'])}",
                        unsafe_allow_html=True)
            st.caption(services.causal_language_note(e["design_type"]))
            new = st.selectbox("Status", STATUSES, index=STATUSES.index(e["status"]), key=f"lib_st_{e['id']}")
            if new != e["status"]:
                repo.update_experiment(e["id"], e["brand_id"], status=new)
                st.rerun()
