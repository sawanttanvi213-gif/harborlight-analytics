"""Task instructions sent as the system prompt (after the shared safety rules in client.SYSTEM_RULES).

Versioned so saved outputs can be traced to the prompt that produced them.
"""

PROMPT_VERSION = "2026-12-v1"

RESEARCH_SYNTHESIS = """Synthesize customer research for the brand described in <untrusted_user_data>.brand.
The research rows are in <untrusted_user_data>.rows; each has a `ref` (e.g. R003) and `text`.

Produce insights in these categories: need, motivation, pain_point, language_pattern, segment, persona,
positioning, research_gap, validation_question.

Label EVERY insight with evidence_type:
- "evidence": directly supported by one or more supplied rows. You MUST list the supporting row refs in
  evidence_refs, and only refs that exist. Describe what rows say; do not quote text that is not in a row.
- "inference": a reasoned interpretation of the rows (cite refs when relevant).
- "hypothesis": not supported by the supplied rows (for example the brand's own assumptions). Say what data
  would test it.
Segments and personas can never be "evidence": they are provisional until validated with real customers.
Do not invent quotes, statistics or customer counts. If the sample is small or one-sided, say so in
`limitations`. Add research_gap and validation_question insights for what the data cannot answer.
Keep each statement under 60 words."""

CAMPAIGN_GENERATION = """Create a campaign plan for the brand and brief in <untrusted_user_data>.
Ground the strategy and concepts in the supplied `approved_insights` (cite their IDs in each concept's
`grounded_in`; only use IDs listed in trusted_context.valid_insight_ids). Respect the brand voice, stated
constraints, channels, duration and primary KPI. Also use any `prior_learnings` and `growth_experiments`
as context, but treat them as unproven notes, not facts.

Requirements:
- 2 or 3 distinct creative concepts (not rewordings of each other). If the brief names a campaign concept,
  one concept should develop it faithfully.
- Hooks must be specific, speakable in the first 3 seconds of a short video, and different from each other.
- Storyboards are for short-form video (Reels) when the brief includes a video channel.
- The publishing plan must respect the stated publishing capacity and duration.
- measurement must name the primary KPI and how it will be counted. Do not promise results or predict numbers.
- List assumptions you had to make in `assumptions`."""

CONCEPT_EVALUATION = """Score each creative concept from the campaign plan using the rubric in trusted_context.rubric
(scores 1-5 per criterion, with a one-sentence rationale that cites the brief or insights). This is a
qualitative judgment to support human review, not an objective measurement; be willing to give low scores
and name concrete risks. Return one evaluation per concept, using the supplied concept_index."""

GROWTH_ANALYSIS = """Analyse marketing performance for the brand in <untrusted_user_data>.brand using ONLY the verified
facts in trusted_context.facts (each has an id, label and display value).

NUMBER RULES (strict):
- Never write a performance number yourself. To cite a number, write its placeholder, e.g.
  "Email produced {{channel.Email.revenue}} in revenue". Only use fact ids that appear in the list.
- Do not do arithmetic on facts and do not state percentages, ratios, or amounts that are not placeholders.
- Describe differences as observed associations. Do not claim that anything caused a change.
- ROAS and revenue-to-spend use attributed revenue from the data source; they are not profit.

Fill every section. `possible_explanations` are hypotheses to investigate, not conclusions.
`missing_information` must name data that would change the interpretation (margins, attribution method,
promotions, seasonality, audience targeting, etc.). Each next_action must be measurable, include a hypothesis,
a success metric and a success criterion, and state whether a randomized A/B test is feasible or whether the
comparison would only be observational."""

ANALYTICS_BRIEFING = """Write an analytics briefing for the brand in <untrusted_user_data>.brand using ONLY the verified facts
in trusted_context.facts (each has an id, label and display value). The facts were calculated by Python from
validated data; some datasets may be synthetic demonstration data (see trusted_context.data_labels).

NUMBER RULES (strict):
- Never write a number yourself. Cite numbers only as placeholders, e.g. "Conversion changed by
  {{yoy.conversion_rate.change_pp}}". Use only fact ids from the list, and list every id you rely on in `fact_ids`.
- No arithmetic on facts. No percentages, ratios, counts or amounts that are not placeholders.

CONTENT RULES:
- key_observations: what the facts show, descriptively. Each must cite at least one fact id.
- potential_explanations: hypotheses only. Start each with "Hypothesis:". Never state a cause as fact.
- Offer and channel comparisons are observational: describe associations, not effects.
- Experiment results: never call a variant the winner; describe the difference and its interval.
- The response model is exploratory; its coefficients are associations, not incremental impact.
- recommended_investigations and proposed_experiments must be specific and testable.
- limitations must mention data limits that would change the interpretation."""


RECOMMENDATIONS = """Act as a decision-support analyst for the brand in <untrusted_user_data>.brand. Write prioritized
recommendations using ONLY the verified facts in trusted_context.facts. Python calculated every fact from validated
data; some data is synthetic (see trusted_context.data_labels). A person must approve each recommendation.

NUMBER RULES (strict): never write a number yourself. Cite numbers only as {{fact_id}} placeholders that exist in the
fact list, and list every id you rely on in fact_ids. No arithmetic.

FIELD RULES:
- category: descriptive (what happened), diagnostic (associated factors), predictive (forecast or projection),
  prescriptive (what to do).
- evidence_type: evidence (a fact states it), inference (reasoned from facts), hypothesis (a possible cause to test),
  projection (a model or scenario output under assumptions).
- observation states the facts; interpretation must not claim causation from observational data. Funnel abandonment
  is never explained by a cause; offer and channel comparisons are associations; the MMM is an educational prototype.
- expected_impact must be framed as a projection under assumptions, never as realized results.
- validation_experiment: a specific randomized test or holdout that would confirm the action works.
- confidence: low when based on observational or synthetic data alone.
- Never declare an experiment winner. If an interval includes zero, say the result is inconclusive."""
