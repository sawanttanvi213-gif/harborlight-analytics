from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go_
import streamlit as st

from ..ai import services
from ..ai.client import AIError
from ..context import AppContext, go
from ..models import RUBRIC_CRITERIA, RUBRIC_SCALE
from ..ui.components import (ai_badge, ai_unavailable, badge, empty_state, esc, evidence_badge, kpi_row,
                             loading_skeleton, note, page_header, show_warnings)
from ..ui.theme import CHART_COLORS

NEW = "+ New campaign"
CRITERIA_LABELS = {k: k.replace("_", " ").title() for k in RUBRIC_CRITERIA}


def _lines(text: str) -> list[str]:
    return [l.strip() for l in text.splitlines() if l.strip()]


def _label(c: dict) -> str:
    return f"{c['name']} ({c['id']})"


def _select_campaign(ctx: AppContext) -> dict | None:
    campaigns = ctx.repo.list_campaigns(ctx.brand["id"])
    labels: dict[str, dict | None] = {NEW: None}
    for c in campaigns:
        labels[_label(c)] = c
    key = f"cc_pick_{ctx.brand['id']}"
    pending = st.session_state.pop("cc_pending_label", None)
    if pending in labels:
        st.session_state[key] = pending  # must be set before the widget is created
    choice = st.selectbox("Active campaign", list(labels), key=key)
    selected = labels.get(choice)
    if selected is not None:
        st.markdown(ai_badge(selected["ai_source"] or "human", selected["status"]), unsafe_allow_html=True)
    return selected


# ------------------------------------------------------------ Brief & generate
def _tab_brief(ctx: AppContext, campaign: dict | None) -> None:
    repo, brand, ai = ctx.repo, ctx.brand, ctx.ai
    approved = repo.list_insights(brand["id"], status="approved")
    learnings = repo.list_learnings(brand["id"])
    growth_exps = repo.list_experiments(brand["id"], origin="growth_pilot")
    if not approved:
        empty_state("No approved customer insights yet",
                    "The campaign plan builds on insights you have reviewed. Approve at least one in Customer research.",
                    "Go to Customer research", lambda: go("ConsumerMind AI"), key="cc_empty_cm")

    brief = (campaign or {}).get("brief") or {}
    ins_labels = {i["id"]: i["statement"][:110] for i in approved}
    cur_ctx = repo.campaign_context(campaign["id"]) if campaign else []
    with st.form(f"brief_form_{campaign['id'] if campaign else 'new'}"):
        c0, c3 = st.columns(2)
        name = c0.text_input("Campaign name", value=(campaign or {}).get("name", ""), placeholder="e.g. Know the full price first")
        kpi = c3.text_input("Primary KPI", value=brief.get("primary_kpi", ""), placeholder="e.g. Completed bookings")
        sel_ins = st.multiselect("Approved customer insights to build on", list(ins_labels), format_func=ins_labels.get,
                                 default=[i for i in cur_ctx if i in ins_labels] or list(ins_labels)[:5])
        with st.expander("Brand settings and options (already filled in)"):
            key_insight = st.text_area("Key consumer insight (in your words)", value=brief.get("key_insight", ""), height=70,
                                       help="Leave blank to let the selected insights speak for themselves.")
            objective = st.text_area("Campaign objective", value=brief.get("objective", brand["objectives"]), height=70)
            audience = st.text_area("Target audience", value=brief.get("audience", brand["audience"]), height=70)
            voice = st.text_input("Brand voice", value=brief.get("voice", brand["voice"]))
            creative = st.text_area("Creative direction", value=brief.get("creative_direction", ""), height=70,
                                    placeholder="Tone, visual style and formats")
            concept = st.text_input("Campaign concept or tagline (optional)",
                                    value=brief.get("campaign_concept", brand["campaign_concept"]))
            channels = st.text_input("Marketing channels", value=brief.get("channels", brand["channels"]))
            constraints = st.text_area("Budget or resource constraints", value=brief.get("constraints", brand["constraints"]),
                                       height=70)
            c1, c2 = st.columns(2)
            duration = c1.number_input("Duration (days)", 1, 180, int(brief.get("duration_days", 21)))
            ppw = c2.number_input("Posts per week", 1, 14, int(brief.get("posts_per_week", 2)))
            sel_learn = st.multiselect("Prior learnings to consider (optional)", [l["id"] for l in learnings],
                                       format_func=lambda x: next(l["text"][:90] for l in learnings if l["id"] == x),
                                       default=[x for x in cur_ctx if x in {l["id"] for l in learnings}])
            sel_exp = st.multiselect("Experiments suggested in Channel performance (optional)", [e["id"] for e in growth_exps],
                                     format_func=lambda x: next(e["hypothesis"][:90] for e in growth_exps if e["id"] == x),
                                     default=[x for x in cur_ctx if x in {e["id"] for e in growth_exps}])
        b1, b2 = st.columns(2)
        save = b1.form_submit_button("Save brief")
        gen = b2.form_submit_button("Save and generate campaign", type="primary")

    if save or gen:
        if not name.strip() or not kpi.strip():
            st.error("Give the campaign a name and a primary KPI so the plan can be measured.")
        else:
            new_brief = {"objective": objective, "audience": audience, "key_insight": key_insight, "voice": voice,
                         "creative_direction": creative, "campaign_concept": concept, "channels": channels,
                         "constraints": constraints, "duration_days": int(duration), "posts_per_week": int(ppw),
                         "primary_kpi": kpi}
            context = [("insight", i) for i in sel_ins] + [("learning", l) for l in sel_learn] + [("experiment", e) for e in sel_exp]
            if campaign:
                repo.update_campaign(campaign["id"], brand["id"], name=name, brief=new_brief)
                repo.set_campaign_context(campaign["id"], brand["id"], context)
                cid = campaign["id"]
            else:
                cid = repo.create_campaign(brand["id"], name, new_brief, context)
            st.session_state["cc_flash"] = "Brief saved."
            if gen:
                if not sel_ins:
                    st.error("Select at least one approved insight so the campaign is grounded in research.")
                else:
                    with loading_skeleton("Generating the campaign plan", blocks=3):
                        try:
                            res = services.generate_campaign(
                                ai, brand, new_brief, [i for i in approved if i["id"] in sel_ins],
                                [l for l in learnings if l["id"] in sel_learn], [e for e in growth_exps if e["id"] in sel_exp])
                        except (AIError, ValueError) as exc:
                            st.error(str(exc))
                        else:
                            out = res.data.model_dump()
                            out["selected_concept_index"] = None
                            repo.update_campaign(cid, brand["id"], output=out, ai_source=res.source, status="draft")
                            st.session_state["cc_warn"] = res.warnings
                            st.session_state["cc_flash"] = "Campaign generated. Review and edit it below."
            st.session_state["cc_pending_label"] = _label(repo.get_campaign(cid, brand["id"]))
            st.rerun()

    if st.session_state.get("cc_flash"):
        st.success(st.session_state.pop("cc_flash"))
    if st.session_state.get("cc_warn"):
        show_warnings(st.session_state.pop("cc_warn"))
    ai_unavailable(ai)
    if campaign and campaign.get("output"):
        _show_output(ctx, campaign)


def _show_output(ctx: AppContext, campaign: dict) -> None:
    repo, brand = ctx.repo, ctx.brand
    out = campaign["output"]
    st.markdown("## Campaign plan")
    st.markdown(ai_badge(campaign["ai_source"] or "human", campaign["status"]), unsafe_allow_html=True)
    st.markdown(f"**Core message.** {esc(out['core_message'])}", unsafe_allow_html=True)
    st.markdown("### Two concepts to choose from")
    cols = st.columns(len(out["concepts"]) or 1)
    for i, c in enumerate(out["concepts"]):
        grounded = ", ".join(c["grounded_in"]) or "none cited (treat as unsupported)"
        cols[i % len(cols)].markdown(
            f'<div class="mi-card"><h4>Concept {i + 1}: {esc(c["title"])}</h4><p>{esc(c["big_idea"])}</p>'
            f'<p>Grounded in <code>{esc(grounded)}</code></p></div>', unsafe_allow_html=True)
    st.caption("Next: score and approve a concept in the Evaluate and approve tab.")

    with st.expander("Edit the plan text (strategy, hooks, captions, calls to action, measurement)"):
        with st.form(f"out_edit_{campaign['id']}"):
            strategy = st.text_area("Strategy", value=out["strategy"], height=120)
            core = st.text_input("Core message", value=out["core_message"])
            hooks = st.text_area("Video hooks (one per line)", value="\n".join(out["hooks"]), height=110)
            captions = st.text_area("Caption variations (one per line)", value="\n".join(out["captions"]), height=110)
            ctas = st.text_area("Calls to action (one per line)", value="\n".join(out["ctas"]), height=80)
            measurement = st.text_area("Measurement recommendations (one per line)", value="\n".join(out["measurement"]),
                                       height=80)
            if st.form_submit_button("Save my edits"):
                out.update(strategy=strategy, core_message=core, hooks=_lines(hooks), captions=_lines(captions),
                           ctas=_lines(ctas), measurement=_lines(measurement))
                repo.update_campaign(campaign["id"], brand["id"], output=out)
                st.success("Edits saved.")
                st.rerun()

    with st.expander("Concept details, storyboard, channels and publishing plan"):
        for i, c in enumerate(out["concepts"]):
            st.markdown(f"**Concept {i + 1}.** {esc(c['core_message'])}  \nWhy: {esc(c['rationale'])}",
                        unsafe_allow_html=True)
        for sb in out["storyboards"]:
            st.markdown(f"**Storyboard: {esc(sb['title'])} ({esc(sb['format'])})**", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(sb["scenes"]).rename(columns={"beat": "Beat", "visual": "Visual",
                                                                   "audio_or_text": "Audio / text on screen"}),
                         width="stretch", hide_index=True)
        if out["channel_suggestions"]:
            st.markdown("**Channel suggestions**")
            for cs in out["channel_suggestions"]:
                st.markdown(f"- **{esc(cs['channel'])}:** {esc(cs['suggestion'])}", unsafe_allow_html=True)
        if out["publishing_plan"]:
            st.markdown("**Publishing plan**")
            st.dataframe(pd.DataFrame(out["publishing_plan"]).rename(columns=str.title), width="stretch", hide_index=True)
        if out["assumptions"]:
            st.markdown("**Assumptions made by the AI**")
            for a in out["assumptions"]:
                st.markdown(f"- {esc(a)}", unsafe_allow_html=True)


# ------------------------------------------------------- Evaluate & approve
def _eval_frame(out: dict, evals: dict[int, dict]) -> pd.DataFrame:
    rows = []
    for i, c in enumerate(out["concepts"]):
        e = evals.get(i)
        row = {"Concept": f"{i + 1}. {c['title']}"}
        if e:
            for k in RUBRIC_CRITERIA:
                row[CRITERIA_LABELS[k]] = e["scores"][k]["score"]
            row["Mean (summary aid)"] = services.overall_rubric_score(e["scores"])
            row["Scored by"] = {"human": "You", "openai": "AI", "demo": "Rule-based"}.get(e["source"], e["source"])
        rows.append(row)
    return pd.DataFrame(rows)


def _tab_evaluate(ctx: AppContext, campaign: dict | None) -> None:
    repo, brand, ai = ctx.repo, ctx.brand, ctx.ai
    if not campaign or not campaign.get("output"):
        empty_state("Generate a campaign first", "Scoring compares the concepts in a generated plan.")
        return
    out = campaign["output"]
    with st.expander("How scoring works (rubric)"):
        st.markdown("Each concept is rated 1 to 5 on six criteria. These are **qualitative judgments to support your "
                    "decision, not measurements**. The mean is only a summary aid; read the individual scores and rationales.")
        for k, v in RUBRIC_CRITERIA.items():
            st.markdown(f"- **{CRITERIA_LABELS[k]}:** {v}")
        st.markdown("Scale: " + "; ".join(f"**{s}** {d}" for s, d in RUBRIC_SCALE.items()))
    if st.button("Score concepts with AI", disabled=ai_unavailable(ai), key=f"ev_run_{campaign['id']}"):
        with loading_skeleton("Scoring the concepts", blocks=2):
            try:
                res = services.evaluate_concepts(ai, brand, campaign["brief"], out["concepts"])
            except (AIError, ValueError) as exc:
                st.error(str(exc))
            else:
                for e in res.data.evaluations:
                    d = e.model_dump()
                    repo.save_evaluation(campaign["id"], e.concept_index, {k: d[k] for k in RUBRIC_CRITERIA} | {"risks": d["risks"]}, res.source)
                show_warnings(res.warnings)
                st.rerun()

    evals = repo.latest_evaluations(campaign["id"])
    if evals:
        df = _eval_frame(out, evals)
        fig = go_.Figure()
        for n, (i, e) in enumerate(sorted(evals.items())):
            fig.add_bar(name=f"Concept {i + 1}", x=[CRITERIA_LABELS[k] for k in RUBRIC_CRITERIA],
                        y=[e["scores"][k]["score"] for k in RUBRIC_CRITERIA], marker_color=CHART_COLORS[n % len(CHART_COLORS)])
        fig.update_layout(barmode="group", yaxis=dict(range=[0, 5], title="Score (1-5)"), height=340, margin=dict(l=10, r=10, t=30, b=10),
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h", yanchor="top", y=-0.15, x=0))
        st.plotly_chart(fig, width="stretch")
        with st.expander("Score table and reasons"):
            st.dataframe(df, width="stretch", hide_index=True)
            for i, e in sorted(evals.items()):
                st.markdown(f"**Concept {i + 1}**")
                for k in RUBRIC_CRITERIA:
                    st.markdown(f"- {CRITERIA_LABELS[k]} ({e['scores'][k]['score']}): {esc(e['scores'][k]['rationale'])}",
                                unsafe_allow_html=True)
                for r in e["scores"].get("risks", []):
                    st.markdown(f"- Risk: {esc(r)}", unsafe_allow_html=True)
    else:
        empty_state("No scores yet", "Press Score concepts, or score each concept yourself below.")

    for i, c in enumerate(out["concepts"]):
        with st.expander(f"Score or revise concept {i + 1} yourself: {c['title']}"):
            prev = evals.get(i)
            with st.form(f"hs_{campaign['id']}_{i}"):
                t = st.text_input("Title", value=c["title"])
                idea = st.text_area("Big idea", value=c["big_idea"], height=80)
                msg = st.text_input("Core message", value=c["core_message"])
                scores = {}
                for k in RUBRIC_CRITERIA:
                    scores[k] = st.slider(CRITERIA_LABELS[k], 1, 5, int(prev["scores"][k]["score"]) if prev else 3,
                                          help=RUBRIC_CRITERIA[k], key=f"sl_{campaign['id']}_{i}_{k}")
                why = st.text_input("Why these scores (optional)", value="")
                s1, s2 = st.columns(2)
                rev = s1.form_submit_button("Save text revisions")
                sc = s2.form_submit_button("Save my scores", type="primary")
            if rev:
                out["concepts"][i].update(title=t, big_idea=idea, core_message=msg)
                repo.update_campaign(campaign["id"], brand["id"], output=out)
                st.success("Revised. Earlier scores describe the earlier wording; score it again if the change is material.")
                st.rerun()
            if sc:
                payload = {k: {"score": scores[k], "rationale": why or "Scored by you."} for k in RUBRIC_CRITERIA} | {"risks": []}
                repo.save_evaluation(campaign["id"], i, payload, "human")
                st.rerun()

    st.markdown("### Approve")
    st.caption("Approval records your decision. The experiment in the next tab tests whether it works.")
    names = [f"{i + 1}. {c['title']}" for i, c in enumerate(out["concepts"])]
    cur = out.get("selected_concept_index")
    pick = st.radio("Concept to run", names, index=cur if isinstance(cur, int) else 0, key=f"pick_{campaign['id']}")
    a1, a2 = st.columns([1, 1])
    if campaign["status"] != "approved":
        if a1.button("Approve campaign", type="primary", key=f"approve_{campaign['id']}"):
            out["selected_concept_index"] = names.index(pick)
            repo.update_campaign(campaign["id"], brand["id"], output=out, status="approved")
            st.rerun()
    else:
        st.markdown(badge("approved", "Approved") + f" Selected concept: {esc(names[cur or 0])}", unsafe_allow_html=True)
        if a1.button("Reopen as draft", key=f"reopen_{campaign['id']}"):
            repo.update_campaign(campaign["id"], brand["id"], status="draft")
            st.rerun()


# --------------------------------------------------------------- Experiments
def _tab_experiments(ctx: AppContext, campaign: dict | None) -> None:
    repo, brand = ctx.repo, ctx.brand
    if not campaign:
        empty_state("Save a campaign first", "Experiments are linked to a campaign so results stay traceable.")
        return
    brief, out = campaign["brief"], campaign.get("output") or {}
    concepts = [c["title"] for c in out.get("concepts", [])]
    sel = out.get("selected_concept_index")
    design = st.radio("Experiment design", ["observational", "randomized_ab"], horizontal=True, key=f"xd_{campaign['id']}",
                      format_func=lambda x: {"observational": "Observational creative comparison",
                                             "randomized_ab": "Randomized A/B test"}[x])
    note(services.causal_language_note(design))
    with st.form(f"exp_form_{campaign['id']}"):
        title = st.text_input("Experiment title")
        hyp = st.text_area("Hypothesis", height=70, placeholder="If we ..., then ... will differ because ...")
        control = st.text_input("Control or comparison concept", value=concepts[sel] if isinstance(sel, int) and sel < len(concepts) else "")
        alt = st.text_input("Alternative concept", value=next((c for j, c in enumerate(concepts) if j != sel), ""))
        kpi = st.text_input("Primary KPI", value=brief.get("primary_kpi", ""))
        guard = st.text_input("Guardrail metrics", placeholder="e.g. average booking value, cancellations")
        method = st.text_area("Measurement method", height=70,
                              placeholder="How will you count it, where, and (for A/B) how is assignment randomized?")
        period = st.text_input("Observation period", value=f"{brief.get('duration_days', 21)} days")
        learn = st.text_area("Expected learning", height=60)
        status = st.selectbox("Status", ["planned", "running", "completed", "abandoned"])
        saved = st.form_submit_button("Save experiment", type="primary")
    if saved:
        fields = dict(title=title, hypothesis=hyp, control_concept=control, alternative_concept=alt, design_type=design,
                      primary_kpi=kpi, guardrail_metrics=guard, measurement_method=method, observation_period=period,
                      expected_learning=learn, status=status)
        if not hyp.strip():
            st.error("An experiment needs a hypothesis.")
        else:
            show_warnings(services.experiment_warnings(fields))
            eid = repo.create_experiment(brand["id"], campaign_id=campaign["id"], **fields)
            st.success(f"Saved experiment {eid}. It is linked to this campaign and available in Channel performance.")

    st.markdown("### Experiments for this campaign")
    exps = repo.list_experiments(brand["id"], campaign_id=campaign["id"])
    if not exps:
        empty_state("No experiments yet", "Define one above so performance data can be tied to a clear question.")
    for e in exps:
        with st.expander(f"{e['title']} ({e['design_type'].replace('_', ' ')}, {e['status']})"):
            st.markdown(f"**Hypothesis:** {esc(e['hypothesis'])}", unsafe_allow_html=True)
            st.markdown(f"**Control:** {esc(e['control_concept'])}  \n**Alternative:** {esc(e['alternative_concept'])}  \n"
                        f"**Primary KPI:** {esc(e['primary_kpi'])}  \n**Guardrails:** {esc(e['guardrail_metrics'])}  \n"
                        f"**Measurement:** {esc(e['measurement_method'])}  \n**Observation period:** {esc(e['observation_period'])}  \n"
                        f"**Expected learning:** {esc(e['expected_learning'])}", unsafe_allow_html=True)
            st.caption(services.causal_language_note(e["design_type"]))
            new_status = st.selectbox("Status", ["planned", "running", "completed", "abandoned"],
                                      index=["planned", "running", "completed", "abandoned"].index(e["status"]), key=f"es_{e['id']}")
            if new_status != e["status"]:
                repo.update_experiment(e["id"], brand["id"], status=new_status)
                st.rerun()
    st.button("Continue to channel performance", on_click=go, args=("GrowthPilot AI",), key="cc_to_gp")


# ------------------------------------------------------------ Campaign memory
def _tab_memory(ctx: AppContext) -> None:
    repo, brand = ctx.repo, ctx.brand
    campaigns = repo.list_campaigns(brand["id"])
    st.markdown("### Campaign memory")
    if not campaigns:
        empty_state("No campaigns saved", "Create a brief in the first tab to start building memory.")
    for c in campaigns:
        t = repo.trace_campaign(c["id"], brand["id"])
        with st.expander(f"{c['name']} ({c['status']})"):
            st.markdown(ai_badge(c["ai_source"] or "human", c["status"]), unsafe_allow_html=True)
            st.markdown("**Built from approved insights:**")
            for i in t["insights"]:
                st.markdown(f"- {evidence_badge(i['evidence_type'])} {esc(i['statement'])} <code>{i['id']}</code>", unsafe_allow_html=True)
            if not t["insights"]:
                st.caption("No insights linked.")
            st.markdown("**Experiments:** " + (", ".join(f"`{e['id']}` ({e['status']})" for e in t["experiments"]) or "none"))
            st.markdown("**Analyses:** " + (", ".join(f"`{a['id']}`" for a in t["analyses"]) or "none"))
            if t["learnings"]:
                st.markdown("**Prior learnings used:**")
                for l in t["learnings"]:
                    st.markdown(f"- {esc(l['text'])}", unsafe_allow_html=True)
    growth = repo.list_experiments(brand["id"], origin="growth_pilot")
    if growth:
        st.markdown("### Experiments proposed from performance analysis")
        for e in growth:
            st.markdown(f"- `{e['id']}` ({e['status']}) {esc(e['hypothesis'])}", unsafe_allow_html=True)
        st.caption("Use these as context in a new brief.")
    learnings = repo.list_learnings(brand["id"])
    if learnings:
        st.markdown("### Learnings reviewed by a person")
        for l in learnings:
            st.markdown(f"- {esc(l['text'])} <code>{l['id']}</code>", unsafe_allow_html=True)


def render(ctx: AppContext) -> None:
    page_header('Campaign plan', 'Which campaign would address those needs, and how will we measure it?')
    if ctx.brand is None:
        empty_state("Data is loading", "Reload the page in a moment.")
        return
    campaign = _select_campaign(ctx)
    t1, t2, t3, t4 = st.tabs(["Brief and plan", "Evaluate and approve", "Experiments", "Campaign memory"])
    with t1:
        _tab_brief(ctx, campaign)
    with t2:
        _tab_evaluate(ctx, campaign)
    with t3:
        _tab_experiments(ctx, campaign)
    with t4:
        _tab_memory(ctx)
