"""Offline DEMO behaviour used only when MI_DEMO_AI=1 and no API key is configured.

These are deterministic, rule based generators (keyword counting and templates). They are NOT
AI output and every result saved from them is tagged ai_source='demo' and labelled as such in
the UI. They exist so the complete workflow can be exercised without credentials.
"""

from __future__ import annotations

import re
from collections import Counter

STOP = set("""a about after all also am an and any are as at be because been but by can could did do does for from get
got had has have he her here him his how i if in into is it its just like me more most my no not of on one only or
other our out over really so some than that the their them then there these they this to too up us very was we were
what when which who will with would you your yours really bit much many lot lots well""".split())
PAIN_CUES = ["wait", "expensive", "price", "slow", "late", "unsure", "afraid", "confusing", "hard", "difficult",
             "worry", "worried", "delay", "shipping", "time", "never", "stuck", "boring", "inconsistent"]


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z']{4,}", text.lower()) if w not in STOP}


def demo_research(trusted: dict, untrusted: dict | list | None) -> dict:
    rows = (untrusted or {}).get("rows", []) if isinstance(untrusted, dict) else []
    n = len(rows)
    df: Counter = Counter()
    by_term: dict[str, list[str]] = {}
    for r in rows:
        for t in _tokens(r["text"]):
            df[t] += 1
            by_term.setdefault(t, []).append(r["ref"])
    cue_hits = {c: [r["ref"] for r in rows if c in r["text"].lower()] for c in PAIN_CUES}
    cue_hits = {c: refs for c, refs in cue_hits.items() if len(refs) >= 2}
    top_cues = sorted(cue_hits, key=lambda c: -len(cue_hits[c]))[:2]
    themes = [t for t, c in df.most_common(40) if c >= 2 and t not in PAIN_CUES][:4]

    insights = []
    for t in themes:
        refs = by_term[t][:6]
        insights.append({"category": "need", "statement": f"The word '{t}' appears in {df[t]} of {n} responses, "
                         f"so it is a recurring theme worth reading closely.", "evidence_type": "evidence",
                         "evidence_refs": refs, "confidence": "low"})
    for c in top_cues:
        insights.append({"category": "pain_point", "statement": f"{len(cue_hits[c])} of {n} responses mention "
                         f"'{c}', which may point to a friction point.", "evidence_type": "evidence",
                         "evidence_refs": cue_hits[c][:6], "confidence": "low"})
    if len(themes) >= 2:
        insights.append({"category": "positioning", "statement": f"Messaging that connects '{themes[0]}' and "
                         f"'{themes[1]}' reflects the most repeated themes and is worth testing.",
                         "evidence_type": "inference", "evidence_refs": by_term[themes[0]][:3], "confidence": "low"})
        insights.append({"category": "persona", "statement": "Provisional persona (unvalidated): a customer who "
                         f"cares about {themes[0]} and {themes[1]}. Confirm with real customer interviews.",
                         "evidence_type": "hypothesis", "evidence_refs": [], "confidence": "low"})
    insights.append({"category": "research_gap", "statement": f"Only {n} responses were analysed; segment "
                     "differences and purchase behaviour cannot be established from this sample.",
                     "evidence_type": "hypothesis", "evidence_refs": [], "confidence": "low"})
    insights.append({"category": "validation_question", "statement": "Ask customers what nearly stopped them from "
                     "buying or enquiring, and what outcome they were hoping for.",
                     "evidence_type": "hypothesis", "evidence_refs": [], "confidence": "low"})
    return {
        "executive_summary": f"Rule-based summary (keyword counting, not AI). {n} responses were scanned; the most "
                             f"repeated themes are: {', '.join(themes) or 'none above the threshold'}.",
        "insights": insights,
        "limitations": ["Rule-based mode only counts repeated words; it cannot interpret meaning or sentiment.",
                        "Small samples cannot support segment or persona conclusions."],
        "next_steps": ["Configure an OpenAI API key for real synthesis.", "Validate themes with 5 to 10 customer conversations."],
    }


def demo_campaign(trusted: dict, untrusted: dict | list | None) -> dict:
    u = untrusted if isinstance(untrusted, dict) else {}
    brand, brief = u.get("brand", {}), u.get("brief", {})
    insights = u.get("approved_insights", [])
    ids = [i["id"] for i in insights][:3]
    name = brand.get("name", "the brand")
    idea = brief.get("campaign_concept") or brand.get("campaign_concept") or f"A signature idea for {name}"
    idea_clean = idea.strip().rstrip(".")
    audience = brief.get("audience") or brand.get("audience") or "the target audience"
    kpi = brief.get("primary_kpi") or "the primary KPI"
    channels = [c.strip() for c in re.split(r"[,;]", brief.get("channels") or brand.get("channels") or "Instagram") if c.strip()][:3]
    first_insight = (insights[0]["statement"][:110] if insights else "your approved customer insight")
    days = int(brief.get("duration_days") or 21)
    weeks = max(1, round(days / 7))
    ppw = int(brief.get("posts_per_week") or 2)
    plan = []
    for w in range(1, weeks + 1):
        for p in range(ppw):
            ch = channels[p % len(channels)]
            plan.append({"when": f"Week {w}, post {p + 1}", "channel": ch, "format": "Short video" if "insta" in ch.lower() else "Post",
                         "content": f"Develop '{idea}' with a different angle from the previous post."})
    return {
        "strategy": f"Rule-based template (not AI). Build the campaign around '{idea}' for {audience}, anchored in the "
                    f"approved insight: {first_insight}. Measure success with {kpi}.",
        "core_message": idea[:280],
        "concepts": [
            {"title": idea[:100], "big_idea": f"Develop the brand's own concept, '{idea}', as a repeatable series.",
             "core_message": idea[:280], "rationale": "Uses the concept named in the brief.", "grounded_in": ids},
            {"title": "Answer the question first", "big_idea": "Lead each piece with the question customers say they "
             "cannot answer yet, then answer it plainly in the same piece.", "core_message": "The answer you were looking for, "
             "before you book.", "rationale": "Takes the approved insight literally: remove the doubt that stops people.",
             "grounded_in": ids[:1]},
        ],
        "hooks": [f"{idea_clean}: the one thing to know before you book.",
                  "Still unsure? Here is the answer in under a minute.",
                  f"What {name} customers ask most, answered."],
        "storyboards": [{"title": "Short explainer", "format": "Short video or carousel", "scenes": [
            {"beat": "Hook", "visual": "The question on screen", "audio_or_text": "Text hook"},
            {"beat": "Answer", "visual": "The answer shown simply, one fact per frame", "audio_or_text": "Voice over or captions"},
            {"beat": "Proof", "visual": "Where to find it on the site", "audio_or_text": "Core message on screen"},
            {"beat": "Call to action", "visual": "The next step on the site", "audio_or_text": "Invite to take the next step"}]}],
        "captions": [f"{idea_clean}. Everything you need to decide, in one place.",
                     "Questions answered before you book."],
        "ctas": ["See the details", "Start your booking"],
        "channel_suggestions": [{"channel": c, "suggestion": "Adapt the same idea to this channel's native format."} for c in channels],
        "publishing_plan": plan[:20],
        "measurement": [f"Primary KPI: {kpi}. Count it consistently in a simple log and compare against the stated target."],
        "assumptions": ["Rule-based mode generated this from templates; no model reasoning was involved."],
    }


def demo_evaluation(trusted: dict, untrusted: dict | list | None) -> dict:
    u = untrusted if isinstance(untrusted, dict) else {}
    brand, brief = u.get("brand", {}), u.get("brief", {})
    concepts = u.get("concepts", [])
    brand_words = _tokens(" ".join([brand.get("positioning", ""), brand.get("voice", "")]))
    kpi_words = _tokens(brief.get("primary_kpi", ""))
    out = []
    for c in concepts:
        text = " ".join([c.get("title", ""), c.get("big_idea", ""), c.get("core_message", "")])
        toks = _tokens(text)
        bscore = 4 if len(toks & brand_words) >= 2 else 3
        ascore = 4 if len(c.get("grounded_in", [])) >= 1 else 2
        clarity = 4 if len(c.get("core_message", "").split()) <= 12 else 3
        kscore = 4 if toks & kpi_words else 3

        def cs(score: int, why: str) -> dict:
            return {"score": score, "rationale": f"Rule-based: {why}"}
        out.append({
            "concept_index": c["index"],
            "brand_alignment": cs(bscore, "overlap between concept wording and brand positioning/voice."),
            "audience_relevance": cs(ascore, "whether the concept cites approved insights."),
            "originality": cs(3, "cannot be judged without a model; defaulted to adequate."),
            "message_clarity": cs(clarity, "length of the core message."),
            "feasibility": cs(3, "defaulted to adequate; review against your real capacity."),
            "kpi_alignment": cs(kscore, "overlap between concept wording and the primary KPI."),
            "risks": ["Scores are placeholder heuristics; replace with your own judgment."],
        })
    return {"evaluations": out}


def _num(display: str) -> float | None:
    try:
        return float(display.replace("$", "").replace(",", "").replace("%", "").replace("x", ""))
    except ValueError:
        return None


def demo_analysis(trusted: dict, untrusted: dict | list | None) -> dict:
    facts = {f["id"]: f for f in trusted.get("facts", [])}
    ch_rev = {m.group(1): _num(f["value"]) for fid, f in facts.items() if (m := re.fullmatch(r"channel\.(.+)\.revenue", fid))}
    ch_rev = {k: v for k, v in ch_rev.items() if v is not None}
    ch_cvr = {m.group(1): _num(f["value"]) for fid, f in facts.items() if (m := re.fullmatch(r"channel\.(.+)\.conversion_rate", fid))}
    ch_cvr = {k: v for k, v in ch_cvr.items() if v is not None}
    ch_roas = {m.group(1): _num(f["value"]) for fid, f in facts.items() if (m := re.fullmatch(r"channel\.(.+)\.roas_paid", fid))}
    ch_roas = {k: v for k, v in ch_roas.items() if v is not None}

    obs = ["Overall, the selected data shows {{overall.revenue}} revenue from {{overall.orders}} orders on "
           "{{overall.spend}} spend."]
    if ch_rev:
        top = max(ch_rev, key=ch_rev.get)
        obs.append(f"{top.replace('_', ' ')} had the highest revenue of any channel: {{{{channel.{top}.revenue}}}}.")
    if ch_cvr:
        best = max(ch_cvr, key=ch_cvr.get)
        worst = min(ch_cvr, key=ch_cvr.get)
        obs.append(f"Conversion rate was highest for {best.replace('_', ' ')} ({{{{channel.{best}.conversion_rate}}}}) "
                   f"and lowest for {worst.replace('_', ' ')} ({{{{channel.{worst}.conversion_rate}}}}).")
    if ch_roas:
        hi, lo = max(ch_roas, key=ch_roas.get), min(ch_roas, key=ch_roas.get)
        obs.append(f"Among channels with ad spend, revenue per ad dollar was highest for {hi.replace('_', ' ')} "
                   f"({{{{channel.{hi}.roas_paid}}}}) and lowest for {lo.replace('_', ' ')} ({{{{channel.{lo}.roas_paid}}}}).")
    if "trend.revenue_second_half_vs_first_half" in facts:
        obs.append("Revenue in the second half of the period compared with the first half changed by "
                   "{{trend.revenue_second_half_vs_first_half}}.")

    actions = []
    worst_cvr = min(ch_cvr, key=ch_cvr.get) if ch_cvr else None
    if worst_cvr:
        actions.append({
            "action": f"Test one landing-page or offer change for traffic from {worst_cvr.replace('_', ' ')}.",
            "hypothesis": "A clearer offer on the landing page will raise the share of sessions that place an order.",
            "success_metric": "Conversion rate (orders / sessions)",
            "success_criterion": f"Variant converts higher than control (control now {{{{channel.{worst_cvr}.conversion_rate}}}}) over the same period.",
            "suggested_design": "randomized_ab"})
    if len(ch_roas) >= 2:
        lo, hi = min(ch_roas, key=ch_roas.get), max(ch_roas, key=ch_roas.get)
        actions.append({
            "action": f"Shift a small share of {lo.replace('_', ' ')} budget to {hi.replace('_', ' ')} for two weeks and compare.",
            "hypothesis": "Marginal spend in the higher revenue-per-ad-dollar channel keeps a similar return.",
            "success_metric": "Revenue-to-spend ratio",
            "success_criterion": f"Blended ratio stays at or above the current {{{{overall.revenue_to_spend}}}}.",
            "suggested_design": "observational"})
    if not actions:
        actions.append({"action": "Collect at least four more weeks of data with spend by channel before changing budgets.",
                        "hypothesis": "A longer window will make channel differences interpretable.",
                        "success_metric": "Days of data", "success_criterion": "At least 28 distinct days.",
                        "suggested_design": "observational"})
    return {
        "executive_summary": "Rule-based summary (not AI). The data covers {{overall.days}} days with "
                             "{{overall.revenue}} revenue and an overall conversion rate of {{overall.conversion_rate}}.",
        "key_observations": obs,
        "business_implications": ["Channel differences suggest where to investigate first, not where to move money without testing."],
        "possible_explanations": ["Differences in audience intent between channels may explain conversion-rate gaps (hypothesis).",
                                  "Promotions or seasonality in part of the period may affect revenue trends (hypothesis)."],
        "missing_information": ["Product margins or cost of goods, so revenue cannot be read as profit.",
                                "How revenue is attributed to channels in the source system.",
                                "Promotions, pricing changes or stock-outs during the period."],
        "recommended_investigations": ["Compare new versus returning customers by channel if that data exists.",
                                       "Check whether campaigns overlap in audience."],
        "next_actions": actions,
        "limitations": ["Rule-based output; it describes the numbers but cannot weigh context.",
                        "Revenue-to-spend ratios use attributed revenue and are not profit or causal impact."],
    }


def demo_briefing(trusted: dict, untrusted: dict | list | None) -> dict:
    """Rule-based OFFLINE DEMO briefing. Picks facts by id; never writes numbers itself."""
    facts = {f["id"]: f for f in trusted.get("facts", [])}

    def has(fid: str) -> bool:
        return fid in facts and facts[fid]["value"] not in ("n/a", "")

    obs, expl, impl, inv, exps = [], [], [], [], []
    if has("yoy.revenue.growth"):
        obs.append({"text": "Rule-based summary (not AI). Revenue changed by {{yoy.revenue.growth}} year over year "
                            "({{yoy.revenue.prior}} to {{yoy.revenue.current}}).",
                    "fact_ids": ["yoy.revenue.growth", "yoy.revenue.prior", "yoy.revenue.current"]})
    if has("yoy.conversion_rate.change_pp"):
        obs.append({"text": "Conversion rate moved from {{yoy.conversion_rate.prior}} to {{yoy.conversion_rate.current}}, "
                            "a change of {{yoy.conversion_rate.change_pp}}.",
                    "fact_ids": ["yoy.conversion_rate.prior", "yoy.conversion_rate.current", "yoy.conversion_rate.change_pp"]})
        expl.append({"text": "Hypothesis: visitor growth came from lower-intent traffic, which can lift bookings while "
                             "diluting the conversion rate.", "fact_ids": ["yoy.conversion_rate.change_pp"]})
    if has("cohort.returning.revenue_share"):
        obs.append({"text": "Returning customers generated {{cohort.returning.revenue_share}} of revenue; first-time "
                            "customers {{cohort.first_time.revenue_share}}.",
                    "fact_ids": ["cohort.returning.revenue_share", "cohort.first_time.revenue_share"]})
    if has("cohort.first_time.conversion_rate") and has("cohort.returning.conversion_rate"):
        obs.append({"text": "Visitor conversion was {{cohort.returning.conversion_rate}} for returning customers and "
                            "{{cohort.first_time.conversion_rate}} for first-time customers (booking-level).",
                    "fact_ids": ["cohort.returning.conversion_rate", "cohort.first_time.conversion_rate"]})
        impl.append({"text": "First-time visitors are the larger audience with the lower conversion, so small "
                             "improvements in their journey matter most for growth.",
                     "fact_ids": ["cohort.first_time.conversion_rate"]})
    if has("funnel.friction_1"):
        obs.append({"text": "The largest observed funnel drop-off is {{funnel.friction_1}}. Overall booking conversion "
                            "is {{funnel.overall_conversion}}.", "fact_ids": ["funnel.friction_1", "funnel.overall_conversion"]})
        expl.append({"text": "Hypothesis: something at the step {{funnel.friction_1}} (for example a price that rises "
                             "after taxes and fees, or a long form) makes visitors leave. The counts alone do not show "
                             "which.", "fact_ids": ["funnel.friction_1"]})
        inv.append({"text": "Compare drop-off at {{funnel.friction_1}} by customer type and channel, and review exit "
                            "survey or session recordings for that step.", "fact_ids": ["funnel.friction_1"]})
    offer_cr = {fid: facts[fid] for fid in facts if fid.startswith("offer.") and fid.endswith(".conversion_rate")}
    if len(offer_cr) >= 2:
        ids = sorted(offer_cr)[:4]
        obs.append({"text": "Offer conversion rates differ (" + "; ".join(f"{facts[i]['label']}: {{{{{i}}}}}" for i in ids)
                            + "). These are descriptive: offers reach different audiences.", "fact_ids": ids})
        impl.append({"text": "Offer differences should not drive budget shifts until a randomized offer test confirms "
                             "them.", "fact_ids": ids[:1]})
    exp_keys = sorted({fid.split(".")[1] for fid in facts if fid.startswith("exp.")})
    for k in exp_keys[:2]:
        if has(f"exp.{k}.abs_lift_pp"):
            obs.append({"text": f"{k.replace('_', '-')}: difference {{{{exp.{k}.abs_lift_pp}}}} (interval "
                                f"{{{{exp.{k}.abs_lift_ci}}}}, p = {{{{exp.{k}.p_value}}}}, design {{{{exp.{k}.design}}}}).",
                        "fact_ids": [f"exp.{k}.abs_lift_pp", f"exp.{k}.abs_lift_ci", f"exp.{k}.p_value", f"exp.{k}.design"]})
    if has("model.test_mape"):
        obs.append({"text": "The exploratory response model's holdout error is {{model.test_mape}} versus "
                            "{{model.seasonal_naive_mape}} for a same-week-last-year baseline.",
                    "fact_ids": ["model.test_mape"] + (["model.seasonal_naive_mape"] if has("model.seasonal_naive_mape") else [])})
    if not obs:
        obs.append({"text": "Rule-based summary (not AI). Too few facts were available for a briefing.",
                    "fact_ids": [next(iter(facts))] if facts else []})
    exps.append({"hypothesis": "A side-by-side cabin comparison table increases the share of visitors who start a booking.",
                 "design": "randomized_ab", "primary_metric": "Start-booking rate among visitors who reach Compare cabins",
                 "rationale": "Addresses a mid-funnel step that loses a large share of visitors.",
                 "fact_ids": ["funnel.review_offer.drop_off_pct"] if has("funnel.review_offer.drop_off_pct") else []})
    exps.append({"hypothesis": "Showing the full price including taxes earlier reduces abandonment between start and "
                               "complete booking.", "design": "randomized_ab", "primary_metric": "Booking completion rate",
                 "rationale": "Addresses a common hypothesis for late-stage drop-off.", "fact_ids": []})
    inv.append({"text": "Check whether the channel mix shifted toward prospecting traffic between the two years.", "fact_ids": []})
    return {
        "key_observations": obs[:8], "potential_explanations": expl, "business_implications": impl,
        "recommended_investigations": inv, "proposed_experiments": exps,
        "limitations": ["Rule-based output: cannot weigh context.",
                        "Offer and channel comparisons are observational; only randomized tests support causal claims."],
    }


def demo_recommendations(trusted: dict, untrusted: dict | list | None) -> dict:
    """Rule-based OFFLINE DEMO recommendations built from fact ids. It never writes numbers itself."""
    facts = {f["id"]: f for f in trusted.get("facts", [])}

    def has(*ids: str) -> bool:
        return all(i in facts and facts[i]["value"] not in ("n/a", "", None) for i in ids)

    recs = []
    if has("funnel.largest_absolute_step", "funnel.largest_relative_step", "scenario.completion_1pp_revenue"):
        recs.append({
            "title": "Test a simpler booking-completion step",
            "category": "prescriptive", "evidence_type": "projection",
            "observation": "Rule-based summary (not AI). The step losing the most visitors is "
                           "{{funnel.largest_absolute_step}}; the step with the highest abandonment rate is "
                           "{{funnel.largest_relative_step}} at {{funnel.largest_relative_rate}}.",
            "evidence": "Funnel counts by stage from the journey data.",
            "fact_ids": ["funnel.largest_absolute_step", "funnel.largest_relative_step", "funnel.largest_relative_rate",
                         "scenario.completion_1pp_revenue", "scenario.completion_1pp_bookings"],
            "interpretation": "Completion is where intent is highest, so a small rate change there is worth a lot. The "
                              "funnel shows where people leave, not why they leave.",
            "recommended_action": "Run a randomized test of a shorter checkout (fewer form fields, clearer price summary).",
            "expected_impact": "Projection: each +1 pp of completion is worth about {{scenario.completion_1pp_bookings}} "
                               "bookings and {{scenario.completion_1pp_revenue}} net revenue if other rates hold.",
            "assumptions": ["Upstream traffic and other step rates stay at their observed levels.",
                            "Average booking value is unchanged."],
            "confidence": "medium",
            "risks": ["Abandonment may be driven by price or availability, which a form change cannot fix."],
            "validation_experiment": "50/50 randomized checkout test, sized with the sample-size calculator before launch.",
            "success_metric": "Booking completion rate (guardrail: average booking value)", "priority": 1})
    if has("offer.Loyalty_Offer.returning_diff_pp", "offer.Loyalty_Offer.returning_diff_ci"):
        recs.append({
            "title": "Validate the Loyalty Offer with a holdout",
            "category": "diagnostic", "evidence_type": "inference",
            "observation": "Among returning customers, Loyalty Offer conversion differs from No Offer by "
                           "{{offer.Loyalty_Offer.returning_diff_pp}} (interval {{offer.Loyalty_Offer.returning_diff_ci}}).",
            "evidence": "Offer performance compared within the eligible population (returning customers).",
            "fact_ids": ["offer.Loyalty_Offer.returning_diff_pp", "offer.Loyalty_Offer.returning_diff_ci"],
            "interpretation": "This is an association. Customers who receive the loyalty offer may already be more "
                              "likely to book, so the difference is not the offer's incremental effect.",
            "recommended_action": "Hold out a random share of eligible returning customers from the loyalty offer.",
            "expected_impact": "Learning: a measured incremental conversion rate and discount cost per incremental booking.",
            "assumptions": ["Eligibility rules stay the same during the test."],
            "confidence": "low",
            "risks": ["Withholding an offer from loyal customers can annoy them; keep the holdout small and time-boxed."],
            "validation_experiment": "Randomized holdout of eligible returning customers for one booking season.",
            "success_metric": "Incremental bookings per thousand eligible customers, net of discount cost", "priority": 2})
    if has("forecast.bookings.model", "forecast.bookings.test_wape", "forecast.bookings.naive_wape"):
        recs.append({
            "title": "Use the weekly forecast for short-term planning",
            "category": "predictive", "evidence_type": "projection",
            "observation": "The selected bookings model ({{forecast.bookings.model}}) had a held-out error of "
                           "{{forecast.bookings.test_wape}} versus {{forecast.bookings.naive_wape}} for last year's value.",
            "evidence": "Chronological holdout of the most recent weeks that the model never saw while being built.",
            "fact_ids": ["forecast.bookings.model", "forecast.bookings.test_wape", "forecast.bookings.naive_wape"],
            "interpretation": "The forecast is more accurate than the simple rule on recent weeks, which makes it useful "
                              "for staffing and budget pacing; it is not a promise.",
            "recommended_action": "Review the next four weeks against the forecast range every Monday.",
            "expected_impact": "Projection: the next weeks' bookings should fall inside the forecast range; weeks "
                               "outside it are flagged early.",
            "assumptions": ["Planned spend and promotions match the forecast inputs."],
            "confidence": "medium",
            "risks": ["Shocks not in the history (new competitors, disruptions) are not anticipated."],
            "validation_experiment": "Track forecast error for the next eight weeks before relying on it for budget moves.",
            "success_metric": "Weekly forecast error (WAPE) stays below the seasonal-naive error", "priority": 3})
    if has("mmm.gate", "mmm.test_wape"):
        recs.append({
            "title": "Treat the MMM budget shift as a test plan, not a decision",
            "category": "prescriptive", "evidence_type": "hypothesis",
            "observation": "The educational MMM quality gate is {{mmm.gate}} with a holdout error of {{mmm.test_wape}}.",
            "evidence": "Educational MMM prototype fitted on a weekly series with a known answer.",
            "fact_ids": ["mmm.gate", "mmm.test_wape", "mmm.label"],
            "interpretation": "Modeled incremental ROAS depends on adstock and saturation choices; it is a hypothesis "
                              "about where spend works, not causal proof.",
            "recommended_action": "Validate the largest proposed budget shift with a geo or time-based holdout first.",
            "expected_impact": "Learning: whether the modeled response holds before money is moved at scale.",
            "assumptions": ["The model's response curves are roughly right inside the observed spend range."],
            "confidence": "low",
            "risks": ["Transform choices can overstate a channel; the ground-truth check shows this happening."],
            "validation_experiment": "Matched-market or on/off holdout for the channel with the largest proposed change.",
            "success_metric": "Incremental bookings per thousand dollars in test vs control markets", "priority": 4})
    if has("period.driver.traffic", "period.driver.conversion"):
        recs.append({
            "title": "Explain the revenue change by its drivers",
            "category": "descriptive", "evidence_type": "evidence",
            "observation": "Traffic contributed {{period.driver.traffic}} and conversion {{period.driver.conversion}} "
                           "to the revenue change ({{period.windows}}).",
            "evidence": "Exact log-mean (LMDI) split of revenue into visitors x conversion x booking value.",
            "fact_ids": ["period.driver.traffic", "period.driver.conversion", "period.windows"],
            "interpretation": "Growth came from more visitors while conversion was a drag; the split is arithmetic, "
                              "not a statement about causes.",
            "recommended_action": "Report growth by driver in the monthly review so traffic gains do not hide conversion losses.",
            "expected_impact": "Clearer accountability between acquisition and on-site conversion teams.",
            "assumptions": [], "confidence": "high", "risks": [],
            "validation_experiment": "Not an experiment: confirm the split each month as new data arrives.",
            "success_metric": "Conversion driver turns non-negative", "priority": 5})
    if not recs:
        first = next(iter(facts), None)
        recs.append({"title": "Load more data before recommending", "category": "descriptive", "evidence_type": "evidence",
                     "observation": "Rule-based summary. Too few calculated facts are available for specific recommendations.",
                     "evidence": "Fact table coverage.", "fact_ids": [first] if first else ["none"],
                     "interpretation": "Recommendations need funnel, offer or forecast facts.",
                     "recommended_action": "Load the campaign, journey and offer datasets.",
                     "expected_impact": "More specific recommendations.", "confidence": "low",
                     "validation_experiment": "Not applicable.", "success_metric": "Facts available", "priority": 1})
    return {"recommendations": recs,
            "limitations": ["Rule-based output, not AI.",
                            "Projections are illustrations, not commercial results."]}
