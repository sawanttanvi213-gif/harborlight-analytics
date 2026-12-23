"""Experiment results: enter or upload control/treatment counts, calculate, and record a human decision."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ..analytics import abtest
from ..analytics.datasets import validate_dataset
from ..analytics.facts import _fmt
from ..context import AppContext
from ..repositories import ALL_DECISION_LABELS, DECISIONS
from ..ui.charts import COLORS, frame_for, style
from ..ui.components import badge, empty_state, esc, note, show_warnings, takeaway


def _arms_from_frame(df: pd.DataFrame, key_prefix: str) -> tuple[dict | None, str]:
    groups = abtest.results_from_rows(df)
    complete = {k: v for k, v in groups.items() if "control" in v and "treatment" in v}
    if not complete:
        st.error("No experiment in this file has both a 'control' and a 'treatment' row.")
        return None, "user_upload"
    key = st.selectbox("Experiment in file", list(complete), key=f"{key_prefix}_key",
                       format_func=lambda k: f"{k}: {complete[k]['name']}")
    return complete[key], key


def render_results(ctx: AppContext) -> None:
    repo = ctx.repo
    exps = repo.list_experiments()
    if not exps:
        empty_state("No experiment plans yet", "Results attach to a plan. Plan one in Campaign plan or Channel performance, "
                                               "or load the travel case, which includes three plans.")
        return
    opts = {f"{e['title']} ({e['id']})": e for e in exps}
    labels = list(opts)
    current = ctx.brand["id"] if ctx.brand else None
    idx = next((i for i, e in enumerate(exps) if e["brand_id"] == current), 0)
    exp = opts[st.selectbox("Experiment plan", labels, index=idx, key="er_plan")]
    brand_id = exp["brand_id"]
    design = exp["design_type"]
    st.markdown(badge("real" if design == "randomized_ab" else "warn",
                      "Randomized A/B test" if design == "randomized_ab" else "Observational comparison (no random assignment)"),
                unsafe_allow_html=True)
    st.caption(f"Primary KPI: {exp['primary_kpi'] or 'not set'}. Hypothesis: {exp['hypothesis']}")

    source = st.radio("Results source", ["Enter numbers", "Upload results CSV", "Saved experiment dataset (this brand)"],
                      horizontal=True, key=f"er_src_{exp['id']}")
    n1 = c1 = n2 = c2 = None
    source_label = "manual_entry"
    if source == "Enter numbers":
        a, b = st.columns(2)
        n1 = a.number_input("Control units", min_value=0, step=1, value=0, key=f"er_n1_{exp['id']}")
        c1 = a.number_input("Control conversions", min_value=0, step=1, value=0, key=f"er_c1_{exp['id']}")
        n2 = b.number_input("Treatment units", min_value=0, step=1, value=0, key=f"er_n2_{exp['id']}")
        c2 = b.number_input("Treatment conversions", min_value=0, step=1, value=0, key=f"er_c2_{exp['id']}")
    else:
        df = None
        if source == "Upload results CSV":
            st.caption("Columns: experiment_key, variant (control/treatment), units, conversions. Optional: experiment_name, "
                       "design_type, unit_definition, revenue.")
            up = st.file_uploader("Results CSV", type=["csv"], key=f"er_up_{exp['id']}")
            if up is not None:
                df, rep = validate_dataset("experiment", up.getvalue().decode("utf-8-sig", errors="replace"))
                for e in rep.errors:
                    st.error(e)
                for w in rep.warnings:
                    st.warning(w)
                source_label = "user_upload"
        else:
            saved = repo.list_analytics_datasets(brand_id, "experiment")
            if not saved:
                st.info("This plan's brand has no saved experiment-results dataset.")
            else:
                ds = saved[0]
                df = frame_for(ds)
                source_label = "demo_synthetic" if ds["source_label"].startswith("demo") else "user_upload"
                st.caption(f"Using {ds['name']} ({ds['id']}).")
        if df is not None:
            arms, key = _arms_from_frame(df, f"er_f_{exp['id']}")
            if arms:
                n1, c1 = int(arms["control"]["units"]), int(arms["control"]["conversions"])
                n2, c2 = int(arms["treatment"]["units"]), int(arms["treatment"]["conversions"])
                file_design = arms.get("design_type")
                if file_design and file_design != design:
                    st.warning(f"The file says this experiment was '{file_design}', but the plan says '{design}'. The plan's "
                               "design is used; fix whichever is wrong.")
                if arms.get("unit_definition"):
                    st.caption(f"Unit: {arms['unit_definition']}")
    with st.expander("Test settings: significance level and planned split"):
        s1, s2 = st.columns(2)
        alpha = s1.selectbox("Significance level (alpha)", [0.05, 0.01, 0.10], key=f"er_alpha_{exp['id']}")
        split = s2.number_input("Planned share of units in control", min_value=0.05, max_value=0.95, value=0.5, step=0.05,
                                key=f"er_split_{exp['id']}", disabled=design == "observational")
    if not n1 or not n2:
        st.info("Enter at least one unit in each arm to calculate results.")
        _saved_results(ctx, exp)
        return
    try:
        res = abtest.analyze_ab(n1, c1, n2, c2, design, alpha, split)
    except ValueError as exc:
        st.error(str(exc))
        _saved_results(ctx, exp)
        return

    st.markdown("### Results")
    lo, hi = res.absolute_lift_ci
    rlo, rhi = res.relative_lift_ci
    need = exp.get("required_sample_per_arm")
    reached = min(res.control_units, res.treatment_units) / need if need else None
    if lo is not None and lo <= 0 <= hi:
        takeaway(f"Not proven yet. The difference is {_fmt(res.absolute_lift * 100, 'pp')}, but its 95% interval runs from "
                 f"{lo * 100:+.2f} to {hi * 100:+.2f} pp and includes zero"
                 + (f", and only {reached:.0%} of the planned sample is in." if reached is not None and reached < 1 else "."))
    elif lo is not None:
        takeaway(f"The difference is {_fmt(res.absolute_lift * 100, 'pp')} and its 95% interval ({lo * 100:+.2f} to "
                 f"{hi * 100:+.2f} pp) excludes zero. A person still decides whether to roll it out.")
    m = st.columns(4)
    m[0].metric("Absolute lift", _fmt(res.absolute_lift * 100, "pp"), help="Treatment rate minus control rate.")
    m[1].metric("95% interval", "n/a" if lo is None else f"{lo * 100:+.2f} to {hi * 100:+.2f} pp",
                help="Newcombe hybrid score interval for the absolute lift.")
    m[2].metric("Relative lift", _fmt(res.relative_lift, "signed_pct"),
                help="n/a when the control rate is zero." if res.relative_lift is None else None)
    m[3].metric("p-value", _fmt(res.p_value, "p"), help=res.test)
    fig = go.Figure()
    rates = [res.control_rate, res.treatment_rate]
    cis = [res.control_ci, res.treatment_ci]
    fig.add_scatter(x=[r * 100 for r in rates], y=["Control", "Treatment"], mode="markers", marker=dict(size=12, color=COLORS[0]),
                    error_x=dict(type="data", symmetric=False, array=[(c[1] - r) * 100 for c, r in zip(cis, rates)],
                                 arrayminus=[(r - c[0]) * 100 for c, r in zip(cis, rates)]), name="Conversion rate")
    fig.update_layout(title="Conversion rate with interval: do the ranges overlap?", xaxis_title="Conversion rate (%)", showlegend=False)
    st.plotly_chart(style(fig, 240), width="stretch")
    show_warnings(res.warnings)
    _plan_check(exp, res)

    with st.expander("Details: both arms, the test used, interpretation and method"):
        _result_details(res, design, rlo, rhi)

    _decision(ctx, exp, res, lo, hi, brand_id, source_label)


def _result_details(res, design: str, rlo, rhi) -> None:
    table = pd.DataFrame([
        {"Arm": "Control", "Units": res.control_units, "Conversions": res.control_conversions,
         "Conversion rate": _fmt(res.control_rate, "pct"),
         "Interval": f"{_fmt(res.control_ci[0], 'pct')} to {_fmt(res.control_ci[1], 'pct')}"},
        {"Arm": "Treatment", "Units": res.treatment_units, "Conversions": res.treatment_conversions,
         "Conversion rate": _fmt(res.treatment_rate, "pct"),
         "Interval": f"{_fmt(res.treatment_ci[0], 'pct')} to {_fmt(res.treatment_ci[1], 'pct')}"},
    ])
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(f"Test: {res.test}. Relative lift interval: "
               + (f"{rlo * 100:+.1f}% to {rhi * 100:+.1f}%." if rlo is not None else "not defined (an arm has zero conversions)."))
    for line in res.interpretation:
        st.markdown(f"- {esc(line)}", unsafe_allow_html=True)
    st.markdown("**Method and assumptions**")
    for a in res.assumptions:
        st.markdown(f"- {a}")
    st.markdown("- Per arm intervals: Wilson score. Difference: Newcombe hybrid score. Relative lift: log risk ratio.")
    st.markdown("- z-test when every expected cell count is at least 5, otherwise Fisher's exact test.")
    if design == "randomized_ab":
        st.markdown(f"- Sample ratio check against the planned split: p = {_fmt(res.srm['p_value'], 'p')}.")


_SOURCE_TEXT = {"manual_entry": "numbers entered by hand", "user_upload": "an uploaded file",
                "demo_synthetic": "the saved dataset", "demo_fictional": "the saved dataset"}


def _decision(ctx: AppContext, exp: dict, res, lo, hi, brand_id: str, source_label: str) -> None:
    repo = ctx.repo
    st.markdown("### Your decision")
    note("No winner is declared automatically. Record what you decided and why; the decision is saved with the numbers "
         "and every change is kept in an audit trail.")
    if lo is not None and lo <= 0 <= hi:
        st.caption("The interval includes zero, so the evidence is inconclusive. Continuing is only appropriate if the "
                   "planned sample size has not been reached; extending a test just to reach significance inflates "
                   "false positives.")
    with st.form(f"er_form_{exp['id']}"):
        decision = st.radio("Decision", list(DECISIONS), format_func=DECISIONS.get)
        why = st.text_area("Why (required for any decision other than 'not decided')", height=70,
                           placeholder="e.g. Interval includes zero and the planned sample was reached; recording as "
                                       "inconclusive and redesigning with a larger effect.")
        as_learning = st.checkbox("Also save the decision as a reviewed learning for this brand")
        mark_done = st.checkbox("Mark the plan as completed", value=exp["status"] != "completed")
        ok = st.form_submit_button("Save result and decision", type="primary")
    if ok:
        try:
            rid = repo.save_experiment_result(brand_id, exp["id"], source_label, res.to_dict(), decision, why)
        except ValueError as exc:
            st.error(str(exc))
        else:
            if as_learning and why.strip():
                repo.add_learning(brand_id, f"Experiment {exp['title']}: {DECISIONS[decision]}. {why.strip()}",
                                  experiment_id=exp["id"], experiment_result_id=rid)
            if mark_done and exp["status"] != "completed":
                repo.update_experiment(exp["id"], brand_id, status="completed")
            st.success(f"Saved result {rid}.")
    _saved_results(ctx, exp)


def _saved_results(ctx: AppContext, exp: dict) -> None:
    rows = ctx.repo.list_experiment_results(exp["brand_id"], exp["id"])
    if not rows:
        st.caption("Saved results for this plan: none saved yet.")
        return
    with st.expander(f"Saved results and audit trail for this plan ({len(rows)})"):
        _saved_rows(ctx, exp, rows)


def _saved_rows(ctx: AppContext, exp: dict, rows: list[dict]) -> None:
    for r in rows:
        s = r["stats"]
        with st.container(border=True):
            st.markdown(f"Decision: **{esc(ALL_DECISION_LABELS.get(r['decision'], r['decision']))}**, saved "
                        f"{esc(r['created_at'])} from {esc(_SOURCE_TEXT.get(r['source_label'], r['source_label']))} "
                        f"<code>{r['id']}</code>", unsafe_allow_html=True)
            st.caption(f"Control {s['control_conversions']}/{s['control_units']} ({_fmt(s['control_rate'], 'pct')}), "
                       f"treatment {s['treatment_conversions']}/{s['treatment_units']} ({_fmt(s['treatment_rate'], 'pct')}), "
                       f"p = {_fmt(s['p_value'], 'p')}. " + (f"Why: {r['decision_note']}" if r["decision_note"] else ""))
            log = ctx.repo.decision_log(exp["brand_id"], r["id"])
            with st.expander(f"Audit trail ({len(log)} entr{'y' if len(log) == 1 else 'ies'}) and change decision"):
                for e in log:
                    st.markdown(f"- {esc(e['created_at'])}: **{esc(ALL_DECISION_LABELS.get(e['decision'], e['decision']))}**"
                                + (f": {esc(e['note'])}" if e["note"] else ""), unsafe_allow_html=True)
                with st.form(f"er_upd_{r['id']}"):
                    nd = st.selectbox("New decision", list(DECISIONS), format_func=DECISIONS.get, key=f"er_nd_{r['id']}")
                    nn = st.text_input("Reason for the change", key=f"er_nn_{r['id']}")
                    if st.form_submit_button("Update decision"):
                        try:
                            ctx.repo.update_experiment_decision(r["id"], exp["brand_id"], nd, nn)
                        except ValueError as exc:
                            st.error(str(exc))
                        else:
                            st.success("Decision updated; the previous one stays in the audit trail.")


def _plan_check(exp: dict, res) -> None:
    """Compare the result with the preregistered plan: sample size reached, achieved power, practical threshold."""
    need = exp.get("required_sample_per_arm")
    if not need:
        st.caption("This plan has no preregistered sample size, minimum detectable effect or stopping rule. "
                   "Plan one under Design and sample size before the next test.")
        return
    reached = min(res.control_units, res.treatment_units) / need
    if reached < 1:
        st.warning("The planned sample size has not been reached. Reading results early (peeking) inflates the "
                   "false positive rate; follow the stopping rule.")
    with st.expander("Against the plan: sample size, power and the stopping rule"):
        c = st.columns(3)
        c[0].metric("Planned units per arm", f"{int(need):,}")
        c[1].metric("Share of plan reached", f"{reached:.0%}")
        if exp.get("baseline_rate") and exp.get("mde"):
            p1 = float(exp["baseline_rate"])
            p2 = p1 + float(exp["mde"]) if (exp.get("mde_type") or "absolute") == "absolute" else p1 * (1 + float(exp["mde"]))
            pw = abtest.achieved_power(res.control_units, res.treatment_units, p1, p2, float(exp.get("alpha") or 0.05))
            c[2].metric("Power for the planned effect", f"{pw:.0%}", help="Chance this sample detects the planned minimum effect.")
        if exp.get("practical_threshold"):
            st.caption("Practical significance: " + abtest.practical_significance(
                res.absolute_lift, res.absolute_lift_ci, float(exp["practical_threshold"])))
        if exp.get("stopping_criteria"):
            st.caption(f"Preregistered stopping rule: {exp['stopping_criteria']}")
