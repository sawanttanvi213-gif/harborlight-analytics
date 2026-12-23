"""Experiment design: business problem, hypothesis, metrics, sample size, duration and stopping rule, saved as a plan."""

from __future__ import annotations

import streamlit as st

from ..analytics import abtest
from ..context import AppContext
from ..ui.components import empty_state, note


def render_design(ctx: AppContext) -> None:
    st.caption("Plan the test before it starts: the sample size, duration and stopping rule are fixed in advance so the "
               "result is not read early or stretched until it looks significant.")
    if ctx.brand is None:
        empty_state("Choose a brand first", "Plans are saved to the selected brand workspace.")
        return
    bid = ctx.brand["id"]
    c1, c2, c3 = st.columns(3)
    base = c1.number_input("Baseline conversion (%)", min_value=0.01, max_value=99.0, value=23.0, step=0.5,
                           key=f"ed_base_{bid}", help="Current rate of the primary metric for the unit being tested.")
    mde_type = c2.radio("Minimum detectable effect is", ["absolute", "relative"], horizontal=True, key=f"ed_mt_{bid}",
                        format_func=lambda x: "percentage points" if x == "absolute" else "percent change")
    mde = c3.number_input("Minimum detectable effect", min_value=0.01, value=2.0 if mde_type == "absolute" else 8.0,
                          step=0.25, key=f"ed_mde_{bid}",
                          help="Smallest change worth detecting: in percentage points (absolute) or percent (relative).")
    with st.expander("More settings: significance, power and daily traffic"):
        c4, c5, c6 = st.columns(3)
        alpha = c4.selectbox("Significance level (alpha)", [0.01, 0.05, 0.10], index=1, key=f"ed_a_{bid}")
        power = c5.selectbox("Statistical power", [0.8, 0.9], key=f"ed_p_{bid}",
                             format_func=lambda x: f"{x:.0%}")
        daily = c6.number_input("Eligible units per day (both arms)", min_value=1, value=900, step=50, key=f"ed_d_{bid}")
    try:
        ss = abtest.sample_size_per_arm(base / 100, mde / 100, alpha, power, mde_type)
    except ValueError as exc:
        st.error(str(exc))
        return
    days = abtest.duration_days(ss["total_n"], daily)
    m = st.columns(4)
    m[0].metric("Units per arm", f"{ss['control_n']:,}")
    m[1].metric("Total units", f"{ss['total_n']:,}")
    m[2].metric("Expected duration", f"{days} days" if days else "n/a",
                help="Total units / eligible units per day. Round up to whole weeks to cover weekday patterns.")
    m[3].metric("Effect to detect", f"{ss['absolute_effect'] * 100:+.2f} pp",
                help=f"{ss['p_control']:.2%} to {ss['p_treatment']:.2%} ({ss['relative_effect']:+.1%} relative).")
    st.caption("Two sided two proportion z-test, equal allocation. Formula in docs/STATISTICAL_METHODS.md.")
    weeks = -(-days // 7) if days else None

    with st.expander("Save these settings as a plan"):
        with st.form(f"ed_form_{bid}"):
            title = st.text_input("Title", placeholder="Cabin comparison table redesign")
            problem = st.text_area("Business problem", height=60,
                                   placeholder="Visitors who reach Compare cabins often leave before starting a booking.")
            hyp = st.text_area("Hypothesis", height=60,
                               placeholder="A side by side cabin table increases the share who start a booking.")
            a, b = st.columns(2)
            control = a.text_input("Control", placeholder="Current cabin list")
            treat = b.text_input("Treatment", placeholder="Side by side comparison table")
            kpi = a.text_input("Primary metric", placeholder="Start-booking rate among Compare-cabins visitors")
            guard = b.text_input("Guardrail metrics", placeholder="Booking completion rate, average booking value")
            practical = a.number_input("Practical threshold (pp)", min_value=0.0, value=float(mde if mde_type == "absolute" else 1.0),
                                       step=0.25, help="Smallest effect that would change the decision.")
            stop = st.text_area("Stopping rule", height=60,
                                value=f"Run {weeks} full week(s) or until {ss['control_n']:,} units per arm, whichever is later. "
                                      "No early stopping for significance; stop early only if a guardrail drops by more than "
                                      "the practical threshold." if weeks else "")
            ok = st.form_submit_button("Save plan", type="primary")
    if ok:
        try:
            eid = ctx.repo.create_experiment(
                bid, origin="growth_pilot", title=title, hypothesis=hyp, business_problem=problem,
                control_concept=control, alternative_concept=treat, design_type="randomized_ab", primary_kpi=kpi,
                guardrail_metrics=guard, baseline_rate=base / 100, mde=mde / 100, mde_type=mde_type, alpha=alpha,
                power=power, required_sample_per_arm=ss["control_n"], daily_eligible_units=float(daily),
                expected_duration_days=days, stopping_criteria=stop, practical_threshold=practical / 100,
                measurement_method="Two proportion z-test (Fisher's exact if cells are small)",
                observation_period=f"{weeks} week(s)" if weeks else "")
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.success(f"Saved plan {eid}. Enter results under Results and decisions when the test ends.")
