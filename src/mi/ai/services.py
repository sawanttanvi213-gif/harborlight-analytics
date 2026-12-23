"""Business-logic wrappers around AIClient. Each function prepares sanitized input, calls the
model, then post-validates the result against ground truth (row refs, insight IDs, fact IDs)."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..analytics.kpis import PLACEHOLDER, facts_for_prompt, find_untraced_numbers
from ..models import (RUBRIC_CRITERIA, AnalyticsBriefing, RecommendationSet, CampaignPlan, EvaluationBatch, GrowthAnalysis, NextAction,
                      ResearchSynthesis)
from . import demo, prompts
from .client import AIClient, AIResult
from .sanitize import clean_text, prepare_research_rows

BRAND_TEXT_FIELDS = ["name", "category", "offering", "audience", "positioning", "voice", "objectives",
                     "customer_problems", "channels", "constraints", "campaign_concept"]


def brand_context(brand: dict) -> dict:
    return {k: clean_text(brand.get(k, ""), 600) for k in BRAND_TEXT_FIELDS}


@dataclass
class ServiceResult:
    data: object
    source: str
    warnings: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)


# ------------------------------------------------------------- ConsumerMind
def synthesize_research(ai: AIClient, brand: dict, rows: list[dict]) -> ServiceResult:
    s = ai.settings
    prep = prepare_research_rows(rows, s.max_research_rows, s.max_row_chars)
    warnings: list[str] = []
    if not prep["rows"]:
        raise ValueError("There are no usable research rows to analyse. Check that the file has a 'text' column with content.")
    if prep["flagged"]:
        warnings.append(f"{len(prep['flagged'])} row(s) contained instruction-like text and were excluded from the AI "
                        f"input: {', '.join(f['ref'] for f in prep['flagged'][:10])}.")
    if prep["omitted_rows"]:
        warnings.append(f"Only the first {s.max_research_rows} rows were analysed to control cost; "
                        f"{prep['omitted_rows']} row(s) were not sent.")
    if prep["truncated_rows"]:
        warnings.append(f"{prep['truncated_rows']} long row(s) were shortened to {s.max_row_chars} characters.")

    result: AIResult = ai.generate(
        ResearchSynthesis, "research_synthesis", prompts.RESEARCH_SYNTHESIS,
        trusted={"valid_row_refs": [r["ref"] for r in prep["rows"]], "prompt_version": prompts.PROMPT_VERSION},
        untrusted={"brand": brand_context(brand), "rows": prep["rows"]},
        demo_fn=demo.demo_research)
    data: ResearchSynthesis = result.data  # type: ignore[assignment]
    valid = {r["ref"] for r in prep["rows"]}
    fixed = 0
    for item in data.insights:
        cleaned_refs = [r for r in item.evidence_refs if r in valid]
        if len(cleaned_refs) != len(item.evidence_refs):
            warnings.append("Some evidence references pointed to rows that do not exist and were removed.")
        item.evidence_refs = cleaned_refs
        if item.evidence_type == "evidence" and not cleaned_refs:
            item.evidence_type = "inference"
            fixed += 1
        if item.category in {"segment", "persona"} and item.evidence_type == "evidence":
            item.evidence_type = "inference"
            fixed += 1
    if fixed:
        warnings.append(f"{fixed} insight(s) claimed to be evidence-based without valid row references (or were "
                        "segments/personas), so they were downgraded to 'AI inference'.")
    return ServiceResult(data=data, source=result.source, warnings=warnings + result.warnings,
                         extra={"flagged": prep["flagged"], "rows_sent": len(prep["rows"])})


REPORT_SECTIONS = [
    ("Customer needs and motivations", {"need", "motivation", "language_pattern"}),
    ("Audience segments", {"segment", "persona"}),
    ("Customer pain points", {"pain_point"}),
    ("Positioning opportunities", {"positioning"}),
]


def build_report(synthesis: dict, insights: list[dict], dataset_rows: list[dict]) -> dict:
    """Assemble the eight-section research report from the saved synthesis + (edited) insights."""
    by_ref = {r["ref"]: r for r in dataset_rows}
    sections = []
    for title, cats in REPORT_SECTIONS:
        sections.append({"title": title, "items": [i for i in insights if i["category"] in cats]})
    cited = []
    for i in insights:
        for ref in i.get("evidence_refs", []):
            if ref in by_ref and ref not in cited:
                cited.append(ref)
    evidence = [{"ref": r, "text": by_ref[r]["text"]} for r in cited[:40]]
    gaps = [i for i in insights if i["category"] in {"research_gap", "validation_question"}]
    return {
        "executive_summary": synthesis.get("executive_summary", ""),
        "sections": sections,
        "supporting_evidence": evidence,
        "limitations": list(synthesis.get("limitations", [])) + [i["statement"] for i in gaps if i["category"] == "research_gap"],
        "next_steps": list(synthesis.get("next_steps", [])) + [i["statement"] for i in gaps if i["category"] == "validation_question"],
    }


# ------------------------------------------------------------ CampaignCraft
def generate_campaign(ai: AIClient, brand: dict, brief: dict, approved_insights: list[dict],
                      learnings: list[dict], growth_experiments: list[dict]) -> ServiceResult:
    if not approved_insights:
        raise ValueError("Approve at least one customer insight in Customer research first, so the campaign is grounded in research.")
    valid_ids = [i["id"] for i in approved_insights]
    untrusted = {
        "brand": brand_context(brand),
        "brief": {k: clean_text(v, 600) for k, v in brief.items()},
        "approved_insights": [{"id": i["id"], "category": i["category"], "statement": clean_text(i["statement"], 500),
                               "evidence_type": i["evidence_type"]} for i in approved_insights],
        "prior_learnings": [{"id": l["id"], "text": clean_text(l["text"], 400)} for l in learnings[:8]],
        "growth_experiments": [{"id": e["id"], "hypothesis": clean_text(e["hypothesis"], 300), "status": e["status"]}
                               for e in growth_experiments[:6]],
    }
    result = ai.generate(CampaignPlan, "campaign_generation", prompts.CAMPAIGN_GENERATION,
                         trusted={"valid_insight_ids": valid_ids, "prompt_version": prompts.PROMPT_VERSION},
                         untrusted=untrusted, demo_fn=demo.demo_campaign)
    plan: CampaignPlan = result.data  # type: ignore[assignment]
    warnings = list(result.warnings)
    ungrounded = 0
    for c in plan.concepts:
        c.grounded_in = [g for g in c.grounded_in if g in valid_ids]
        if not c.grounded_in:
            ungrounded += 1
    if ungrounded:
        warnings.append(f"{ungrounded} concept(s) do not cite any approved insight. Treat them as unsupported ideas.")
    return ServiceResult(data=plan, source=result.source, warnings=warnings)


def evaluate_concepts(ai: AIClient, brand: dict, brief: dict, concepts: list[dict]) -> ServiceResult:
    indexed = [{"index": i, **{k: clean_text(v, 600) if isinstance(v, str) else v for k, v in c.items()}}
               for i, c in enumerate(concepts)]
    result = ai.generate(
        EvaluationBatch, "concept_evaluation", prompts.CONCEPT_EVALUATION,
        trusted={"rubric": RUBRIC_CRITERIA, "valid_concept_indexes": [c["index"] for c in indexed],
                 "prompt_version": prompts.PROMPT_VERSION},
        untrusted={"brand": brand_context(brand), "brief": {k: clean_text(v, 400) for k, v in brief.items()},
                   "concepts": indexed},
        demo_fn=demo.demo_evaluation)
    batch: EvaluationBatch = result.data  # type: ignore[assignment]
    valid = {c["index"] for c in indexed}
    kept = [e for e in batch.evaluations if e.concept_index in valid]
    warnings = list(result.warnings)
    if len(kept) != len(batch.evaluations):
        warnings.append("Evaluations for unknown concepts were discarded.")
    missing = valid - {e.concept_index for e in kept}
    if missing:
        warnings.append(f"No evaluation was returned for concept(s) {sorted(missing)}.")
    batch.evaluations = kept
    return ServiceResult(data=batch, source=result.source, warnings=warnings)


def overall_rubric_score(scores: dict) -> float | None:
    """Unweighted mean of the six criteria. A summary aid only, shown beside the individual scores."""
    vals = [scores[c]["score"] for c in RUBRIC_CRITERIA if c in scores]
    return round(sum(vals) / len(vals), 2) if len(vals) == len(RUBRIC_CRITERIA) else None


DESIGN_NOTES = {
    "randomized_ab": ("Randomized A/B: groups are randomly assigned, so a difference in the main KPI can be "
                      "attributed to the change, within normal statistical uncertainty."),
    "observational": ("Observational: no random assignment, so differences are associations only. "
                      "Do not claim the change caused the result."),
}


def causal_language_note(design_type: str) -> str:
    return DESIGN_NOTES.get(design_type, DESIGN_NOTES["observational"])


_CAUSAL_WORDS = ("cause", "caused", "causes", "because of", "drives", "drove", "leads to", "led to", "results in",
                 "proves", "will increase", "will raise")


def experiment_warnings(fields: dict) -> list[str]:
    """Design-quality checks shown before an experiment is saved. They warn; they do not block."""
    warns: list[str] = []
    design = fields.get("design_type")
    text = " ".join(str(fields.get(k, "")) for k in ("hypothesis", "expected_learning")).lower()
    method = str(fields.get("measurement_method", "")).lower()
    if design == "observational" and any(w in text for w in _CAUSAL_WORDS):
        warns.append("This is an observational comparison, but the wording claims a cause. Use 'is associated with' or "
                     "'we will look for a difference', because without random assignment other factors can explain the result.")
    if design == "randomized_ab" and "random" not in method:
        warns.append("A randomized A/B test needs a described random assignment (for example, 'a coin flip decides which "
                     "variant each follower or message receives'). Add it to the measurement method, or switch to observational.")
    if not str(fields.get("primary_kpi", "")).strip():
        warns.append("Choose one primary KPI so the result can be judged before you see the data.")
    if not str(fields.get("observation_period", "")).strip():
        warns.append("Set an observation period up front to avoid stopping when the numbers look good.")
    return warns


# -------------------------------------------------------------- GrowthPilot
@dataclass
class Grounding:
    used_fact_ids: list[str]
    unknown_fact_ids: list[str]
    untraced_numbers: list[dict]

    def to_dict(self) -> dict:
        return {"used_fact_ids": self.used_fact_ids, "unknown_fact_ids": self.unknown_fact_ids,
                "untraced_numbers": self.untraced_numbers}


def analysis_text_fields(a: GrowthAnalysis) -> list[tuple[str, str]]:
    out = [("executive_summary", a.executive_summary)]
    for name in ("key_observations", "business_implications", "possible_explanations", "missing_information",
                 "recommended_investigations", "limitations"):
        out += [(name, t) for t in getattr(a, name)]
    for act in a.next_actions:
        out += [("next_actions.action", act.action), ("next_actions.hypothesis", act.hypothesis),
                ("next_actions.success_criterion", act.success_criterion)]
    return out


def check_grounding(a: GrowthAnalysis, facts: dict[str, dict]) -> Grounding:
    used, unknown, untraced = [], [], []
    for field_name, text in analysis_text_fields(a):
        for m in PLACEHOLDER.finditer(text):
            fid = m.group(1)
            (used if fid in facts else unknown).append(fid)
        nums = find_untraced_numbers(text)
        if nums:
            untraced.append({"field": field_name, "numbers": nums, "text": text[:160]})
    return Grounding(sorted(set(used)), sorted(set(unknown)), untraced)


def analyze_performance(ai: AIClient, brand: dict, facts: dict[str, dict], context_notes: str = "",
                        objective: str = "") -> ServiceResult:
    result = ai.generate(
        GrowthAnalysis, "growth_analysis", prompts.GROWTH_ANALYSIS,
        trusted={"facts": facts_for_prompt(facts), "prompt_version": prompts.PROMPT_VERSION},
        untrusted={"brand": brand_context(brand), "objective": clean_text(objective, 400),
                   "analyst_notes": clean_text(context_notes, 800)},
        demo_fn=demo.demo_analysis)
    analysis: GrowthAnalysis = result.data  # type: ignore[assignment]
    grounding = check_grounding(analysis, facts)
    warnings = list(result.warnings)
    if grounding.unknown_fact_ids:
        warnings.append("The AI referenced fact IDs that do not exist; those values are shown as [unverified]: "
                        + ", ".join(grounding.unknown_fact_ids))
    if grounding.untraced_numbers:
        warnings.append(f"{len(grounding.untraced_numbers)} statement(s) contain numbers that are not tied to calculated "
                        "data. They are flagged below and should not be relied on.")
    return ServiceResult(data=analysis, source=result.source, warnings=warnings, extra={"grounding": grounding})


def experiment_fields_from_action(action: dict, facts: dict[str, dict] | None = None) -> dict:
    """Pre-fill an experiment plan from an analyst recommendation (human edits before saving).

    Placeholders such as {{channel.Email.conversion_rate}} are resolved to verified values so the
    saved plan contains real numbers from the data, never model-written ones.
    """
    from ..analytics.kpis import render_with_facts

    na = NextAction.model_validate(action)
    if facts is not None:
        rendered = {k: render_with_facts(v, facts)[0] if isinstance(v, str) else v for k, v in na.model_dump().items()}
        na = NextAction.model_validate(rendered)
    design = na.suggested_design
    method = ("Randomly assign comparable units to control or alternative and compare the primary KPI between groups."
              if design == "randomized_ab" else
              "Compare matched periods or posts without random assignment; report differences as associations.")
    return {
        "title": na.action[:80],
        "hypothesis": na.hypothesis,
        "control_concept": "Current approach (no change).",
        "alternative_concept": na.action,
        "design_type": design,
        "primary_kpi": na.success_metric,
        "guardrail_metrics": "Spend, refund or complaint rate, and any metric that could worsen if the primary KPI improves.",
        "measurement_method": method,
        "observation_period": "",
        "expected_learning": na.success_criterion,
        "status": "planned",
    }


# ------------------------------------------------------ Analytics briefing
BRIEFING_SECTIONS = ["key_observations", "potential_explanations", "business_implications", "recommended_investigations"]


def validate_briefing(b, facts: dict[str, dict]) -> tuple[dict, dict]:
    """Check every statement against the verified fact table.

    Rules: placeholders must name real fact ids; listed fact_ids must exist (unknown ones are removed); a statement
    that writes a number outside a placeholder is REJECTED (not shown as accepted, not saveable); a key observation
    must cite at least one valid fact. Returns (clean briefing dict with accepted items, validation report).
    """
    assert isinstance(b, AnalyticsBriefing)
    accepted: dict[str, list] = {k: [] for k in BRIEFING_SECTIONS + ["proposed_experiments"]}
    rejected: list[dict] = []
    removed_ids: set[str] = set()
    used: set[str] = set()

    def check(section: str, text_fields: list[str], fact_ids: list[str]) -> tuple[bool, list[str], str]:
        placeholder_ids = [m.group(1) for t in text_fields for m in PLACEHOLDER.finditer(t)]
        unknown_ph = [f for f in placeholder_ids if f not in facts]
        if unknown_ph:
            return False, [], f"cites unknown fact id(s): {', '.join(sorted(set(unknown_ph)))}"
        nums = [n for t in text_fields for n in find_untraced_numbers(t)]
        if nums:
            return False, [], f"contains number(s) not tied to calculated data: {', '.join(nums[:5])}"
        valid = [f for f in fact_ids if f in facts]
        removed_ids.update(f for f in fact_ids if f not in facts)
        valid = sorted(set(valid) | set(placeholder_ids))
        if section == "key_observations" and not valid:
            return False, [], "a key observation must cite at least one verified fact"
        return True, valid, ""

    for section in BRIEFING_SECTIONS:
        for item in getattr(b, section):
            ok, ids, why = check(section, [item.text], item.fact_ids)
            if section == "potential_explanations" and ok and not item.text.lower().lstrip().startswith("hypothesis"):
                item = item.model_copy(update={"text": "Hypothesis: " + item.text})
            if ok:
                accepted[section].append({"text": item.text, "fact_ids": ids})
                used.update(ids)
            else:
                rejected.append({"section": section, "text": item.text[:300], "reason": why})
    for pe in b.proposed_experiments:
        ok, ids, why = check("proposed_experiments", [pe.hypothesis, pe.rationale, pe.primary_metric], pe.fact_ids)
        if ok:
            accepted["proposed_experiments"].append({**pe.model_dump(), "fact_ids": ids})
            used.update(ids)
        else:
            rejected.append({"section": "proposed_experiments", "text": pe.hypothesis[:300], "reason": why})
    lim_ok = []
    for text in b.limitations:
        nums = find_untraced_numbers(text)
        unknown = [m.group(1) for m in PLACEHOLDER.finditer(text) if m.group(1) not in facts]
        if nums or unknown:
            rejected.append({"section": "limitations", "text": text[:300],
                             "reason": "contains an untraced number or unknown fact id"})
        else:
            lim_ok.append(text)
    accepted["limitations"] = lim_ok
    report = {"used_fact_ids": sorted(used), "removed_unknown_fact_ids": sorted(removed_ids), "rejected": rejected,
              "accepted_count": sum(len(v) for k, v in accepted.items() if k != "limitations") + len(lim_ok)}
    return accepted, report


def brief_analytics(ai: AIClient, brand: dict, facts: dict[str, dict], data_labels: list[str],
                    question: str = "") -> ServiceResult:
    if not facts:
        raise ValueError("There are no calculated facts yet. Load analytics data first.")
    result = ai.generate(
        AnalyticsBriefing, "analytics_briefing", prompts.ANALYTICS_BRIEFING,
        trusted={"facts": facts_for_prompt(facts), "data_labels": data_labels, "prompt_version": prompts.PROMPT_VERSION},
        untrusted={"brand": brand_context(brand), "business_question": clean_text(question, 400)},
        demo_fn=demo.demo_briefing)
    accepted, report = validate_briefing(result.data, facts)
    warnings = list(result.warnings)
    if report["removed_unknown_fact_ids"]:
        warnings.append("Unknown fact IDs were removed from the citations: " + ", ".join(report["removed_unknown_fact_ids"]))
    if report["rejected"]:
        warnings.append(f"{len(report['rejected'])} statement(s) were rejected because they cite unknown facts or write "
                        "numbers that were not calculated. They are listed separately and cannot be saved.")
    return ServiceResult(data=accepted, source=result.source, warnings=warnings, extra={"validation": report})


RECO_TEXT_FIELDS = ["title", "observation", "evidence", "interpretation", "recommended_action", "expected_impact",
                    "validation_experiment", "success_metric"]
CAUSAL_PHRASES = ("caused by", "causes ", "because of the offer", "drove ", "proves", "guarantee")


def validate_recommendations(rs, facts: dict[str, dict]) -> tuple[list[dict], dict]:
    """Accept a recommendation only if every number is a known placeholder, it cites at least one real fact, and it
    makes no causal or guaranteed-outcome claim. Rejected items are returned separately and cannot be saved."""
    assert isinstance(rs, RecommendationSet)
    accepted, rejected = [], []
    for r in rs.recommendations:
        texts = [getattr(r, f) for f in RECO_TEXT_FIELDS] + r.assumptions + r.risks
        ph = [m.group(1) for t in texts for m in PLACEHOLDER.finditer(t)]
        unknown = sorted({f for f in ph if f not in facts})
        nums = [n for t in texts for n in find_untraced_numbers(t)]
        valid = sorted({f for f in r.fact_ids if f in facts} | {f for f in ph if f in facts})
        low = " ".join(texts).lower()
        reason = ""
        if unknown:
            reason = f"cites unknown fact id(s): {', '.join(unknown)}"
        elif nums:
            reason = f"contains number(s) not tied to calculated data: {', '.join(nums[:5])}"
        elif not valid:
            reason = "cites no verified fact"
        elif any(p in low for p in CAUSAL_PHRASES):
            reason = "makes a causal or guaranteed-outcome claim the data cannot support"
        elif r.evidence_type == "projection" and "projection" not in r.expected_impact.lower() and \
                "learning" not in r.expected_impact.lower():
            reason = "expected impact of a projection must be labelled as a projection"
        if reason:
            rejected.append({"title": r.title, "reason": reason})
        else:
            d = r.model_dump()
            d["fact_ids"] = valid
            d["approval_status"] = "pending_review"
            accepted.append(d)
    accepted.sort(key=lambda d: d["priority"])
    lim = [t for t in rs.limitations if not find_untraced_numbers(t)]
    return accepted, {"rejected": rejected, "limitations": lim, "accepted_count": len(accepted)}


def recommend(ai: AIClient, brand: dict, facts: dict[str, dict], data_labels: list[str], question: str = "") -> ServiceResult:
    if not facts:
        raise ValueError("There are no calculated facts yet. Load analytics data first.")
    result = ai.generate(
        RecommendationSet, "recommendations", prompts.RECOMMENDATIONS,
        trusted={"facts": facts_for_prompt(facts), "data_labels": data_labels, "prompt_version": prompts.PROMPT_VERSION},
        untrusted={"brand": brand_context(brand), "business_question": clean_text(question, 400)},
        demo_fn=demo.demo_recommendations)
    accepted, report = validate_recommendations(result.data, facts)
    warnings = list(result.warnings)
    if report["rejected"]:
        warnings.append(f"{len(report['rejected'])} recommendation(s) were rejected by validation and cannot be saved.")
    return ServiceResult(data=accepted, source=result.source, warnings=warnings, extra={"validation": report})
