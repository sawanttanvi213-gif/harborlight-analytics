"""Markdown exports. Pure functions over repository data (easy to test, no Streamlit)."""

from __future__ import annotations

import re

from .analytics.kpis import render_with_facts
from .models import CATEGORY_LABELS, EVIDENCE_LABELS
from .repositories import Repository


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "_None recorded._"


def research_report_markdown(brand: dict, report: dict) -> str:
    lines = [f"# Consumer research report: {public_name(brand['name'])}", "",
             "_Insights are labelled by evidence level. Personas and segments are provisional until validated "
             "with real customers._", "", "## 1. Executive summary", report.get("executive_summary") or "_Not generated._", ""]
    n = 2
    for section in report.get("sections", []):
        lines += [f"## {n}. {section['title']}"]
        if not section["items"]:
            lines.append("_No insights in this section yet._")
        for it in section["items"]:
            refs = f" (rows: {', '.join(it['evidence_refs'])})" if it.get("evidence_refs") else ""
            lines.append(f"- **[{EVIDENCE_LABELS.get(it['evidence_type'], it['evidence_type'])}; {it['status']}]** "
                         f"{it['statement']}{refs}")
        lines.append("")
        n += 1
    lines += [f"## {n}. Supporting evidence (rows cited above)"]
    lines += [f"- {e['ref']}: {e['text']}" for e in report.get("supporting_evidence", [])] or ["_No rows cited._"]
    lines += ["", f"## {n + 1}. Research limitations", _bullets(report.get("limitations", [])), "",
              f"## {n + 2}. Recommended next steps", _bullets(report.get("next_steps", [])), ""]
    return "\n".join(lines)


def analysis_markdown(analysis: dict) -> str:
    facts, a = analysis["facts"], analysis["analysis"]

    def r(text: str) -> str:
        return render_with_facts(text, facts)[0]

    lines = ["## Growth analysis", f"_Source: {analysis['ai_source']}. Numbers come from calculated data via fact IDs._", "",
             "### Executive summary", r(a["executive_summary"]), ""]
    for title, key in [("Key observations", "key_observations"), ("Business implications", "business_implications"),
                       ("Possible explanations (hypotheses)", "possible_explanations"),
                       ("Missing information", "missing_information"),
                       ("Recommended investigations", "recommended_investigations")]:
        lines += [f"### {title}", _bullets([r(t) for t in a.get(key, [])]), ""]
    lines += ["### Measurable next actions"]
    for act in a.get("next_actions", []):
        lines.append(f"- **{r(act['action'])}** Hypothesis: {r(act['hypothesis'])} Metric: {act['success_metric']}. "
                     f"Success criterion: {r(act['success_criterion'])} (design: {act['suggested_design']})")
    lines += ["", "### Limitations and uncertainties", _bullets([r(t) for t in a.get("limitations", [])]), ""]
    used = analysis.get("grounding", {}).get("used_fact_ids", [])
    if used:
        lines += ["### Supporting evidence (verified values cited)"]
        lines += [f"- `{f}`: {facts[f]['label']} = {facts[f]['display']}" for f in used if f in facts]
    return "\n".join(lines)


def public_name(name: str) -> str:
    """The brand name as people see it. The stored demo name keeps its "(fictional)" tag as an internal key."""
    return name.replace(" (fictional)", "")


def brand_report_markdown(repo: Repository, brand_id: str) -> str:
    brand = repo.get_brand(brand_id)
    if brand is None:
        raise ValueError("Brand not found.")
    lines = [f"# Brand intelligence report: {public_name(brand['name'])}", ""]
    lines += [
             f"**Category:** {brand['category']}  ", f"**Positioning:** {brand['positioning']}  ",
             f"**Objective:** {brand['objectives']}", ""]
    approved = repo.list_insights(brand_id, status="approved")
    lines += ["## Approved customer insights (Customer research)"]
    lines += [f"- `{i['id']}` [{CATEGORY_LABELS.get(i['category'], i['category'])}; "
              f"{EVIDENCE_LABELS.get(i['evidence_type'])}] {i['statement']}" for i in approved] or ["_None approved yet._"]
    lines += ["", "## Campaigns (Campaign plan)"]
    campaigns = repo.list_campaigns(brand_id)
    if not campaigns:
        lines.append("_No campaigns yet._")
    for c in campaigns:
        trace = repo.trace_campaign(c["id"], brand_id)
        lines.append(f"- `{c['id']}` **{c['name']}** ({c['status']}); built from insights: "
                     f"{', '.join(i['id'] for i in trace['insights']) or 'none'}")
        for e in trace["experiments"]:
            lines.append(f"  - Experiment `{e['id']}` [{e['design_type']}, {e['status']}]: {e['hypothesis']}")
    growth_exps = repo.list_experiments(brand_id, origin="growth_pilot")
    if growth_exps:
        lines += ["", "## Experiments proposed from performance analysis (Channel performance)"]
        lines += [f"- `{e['id']}` [{e['design_type']}, {e['status']}] {e['hypothesis']} (from analysis `{e['source_analysis_id']}`)"
                  for e in growth_exps]
    lines += ["", "## Performance analyses (Channel performance)"]
    analyses = repo.list_analyses(brand_id)
    if not analyses:
        lines.append("_No analyses saved yet._")
    for a in analyses[:3]:
        lines += ["", f"### Analysis `{a['id']}` ({a['created_at']})", analysis_markdown(a)]
    lines += ["", "## Analytics datasets"]
    data = [(d["name"], d["id"], d["source_label"], d["row_count"], "campaign performance") for d in repo.list_perf_datasets(brand_id)]
    data += [(d["name"], d["id"], d["source_label"], d["row_count"], d["kind"]) for d in repo.list_analytics_datasets(brand_id)]
    lines += [f"- `{i}` {n} ({kind}; {rows:,} rows"
              f"{'' if src.startswith('demo') else '; user upload'})" for n, i, src, rows, kind in data] \
        or ["_No datasets yet._"]
    results = repo.list_experiment_results(brand_id)
    lines += ["", "## Experiment results and human decisions"]
    if not results:
        lines.append("_No results recorded yet._")
    for r in results:
        s_ = r["stats"]
        exp = repo.get_experiment(r["experiment_id"], brand_id)
        lo, hi = s_["absolute_lift_ci"]
        p = s_["p_value"]
        src = r["source_label"] or ""
        src_note = "" if src.startswith("demo") else f"; source {src}"
        lines.append(
            f"- `{r['id']}` {exp['title'] if exp else r['experiment_id']} [{s_['design_type']}{src_note}]: "
            f"control {s_['control_conversions']}/{s_['control_units']}, treatment {s_['treatment_conversions']}/"
            f"{s_['treatment_units']}; difference {s_['absolute_lift'] * 100:+.2f} pp"
            + (f" (95% interval {lo * 100:+.2f} to {hi * 100:+.2f} pp)" if lo is not None else "")
            + (f", p = {p:.4f}" if p is not None else "") + f". {s_['test']}. "
            f"Decision: **{r['decision'].replace('_', ' ')}**" + (f" ({r['decision_note']})" if r["decision_note"] else ""))
    lines += ["", "## Recommendations and human review"]
    recs = repo.list_recommendations(brand_id)
    if not recs:
        lines.append("_No recommendations generated yet._")
    for r in recs:
        c = r["content"]
        vals = c.get("fact_values") or {}
        def fill(text: str) -> str:
            return re.sub(r"\{\{\s*([A-Za-z0-9_.\-]+)\s*\}\}", lambda m: vals.get(m.group(1), f"[{m.group(1)}]"), text or "")
        status = {"pending_review": "WAITING FOR REVIEW", "approved": "APPROVED", "rejected": "REJECTED"}.get(r["status"], r["status"])
        src = "rule based, not AI" if r["ai_source"] == "demo" else r["ai_source"]
        lines += ["", f"### `{r['id']}` {c.get('title', '')} ({status}; source: {src}; created {r['created_at']})",
                  f"- Observation: {fill(c.get('observation'))}",
                  f"- Hypothesis (not proven): {fill(c.get('interpretation'))}",
                  f"- Action: {fill(c.get('recommended_action'))}",
                  f"- Validation experiment: {fill(c.get('validation_experiment'))}",
                  f"- Success metric: {fill(c.get('success_metric'))}",
                  f"- Confidence: {c.get('confidence', '')}; risks: {'; '.join(c.get('risks') or []) or 'none stated'}",
                  "- Facts cited: " + (", ".join(f"`{f}` = {vals.get(f, 'value not stored')}" for f in c.get("fact_ids", [])) or "none")]
        if r["status"] != "pending_review":
            lines.append(f"- Human review ({r.get('reviewed_at') or ''}): {r['reviewer_note']}")
    briefings = repo.list_briefings(brand_id)
    lines += ["", "## AI briefings (numbers from verified facts only)"]
    if not briefings:
        lines.append("_No briefings saved yet._")
    for b in briefings[:3]:
        facts = b["facts"]
        lines += ["", f"### Briefing `{b['id']}` ({b['created_at']}; source: "
                      f"{'rule based, not AI' if b['ai_source'] == 'demo' else b['ai_source']})"]
        for sec, title in [("key_observations", "Key observations"), ("potential_explanations", "Potential explanations (hypotheses)"),
                           ("business_implications", "Business implications"), ("recommended_investigations", "Recommended investigations")]:
            items = b["briefing"].get(sec, [])
            lines += [f"**{title}**", _bullets([render_with_facts(i["text"], facts)[0] for i in items])]
        rejected = b["validation"].get("rejected", [])
        if rejected:
            lines.append(f"_{len(rejected)} statement(s) were rejected by fact validation and are not shown._")
    lines += ["", "## Learnings reviewed by a person"]
    lines += [f"- `{l['id']}` {l['text']}" + (f" (analysis `{l['analysis_id']}`)" if l["analysis_id"] else "")
              + (f" (briefing `{l['briefing_id']}`)" if l.get("briefing_id") else "")
              + (f" (experiment result `{l['experiment_result_id']}`)" if l.get("experiment_result_id") else "")
              for l in repo.list_learnings(brand_id)] or ["_None recorded yet._"]
    lines += ["", "---", "AI suggestions are not established knowledge until a person has reviewed them."]
    return "\n".join(lines)
