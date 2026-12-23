"""Pydantic schemas for every structured AI output. Outputs that do not validate are rejected."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

INSIGHT_CATEGORIES = [
    "need", "motivation", "pain_point", "language_pattern", "segment", "persona",
    "positioning", "research_gap", "validation_question",
]
EVIDENCE_TYPES = ["evidence", "inference", "hypothesis"]

CATEGORY_LABELS = {
    "need": "Need", "motivation": "Motivation", "pain_point": "Pain point",
    "language_pattern": "Language pattern", "segment": "Audience segment", "persona": "Provisional persona",
    "positioning": "Positioning opportunity", "research_gap": "Research gap",
    "validation_question": "Question to validate",
}
EVIDENCE_LABELS = {
    "evidence": "From your data",
    "inference": "AI inference",
    "hypothesis": "Unverified hypothesis",
}


# ----------------------------------------------------------------- ConsumerMind
class InsightItem(BaseModel):
    category: Literal["need", "motivation", "pain_point", "language_pattern", "segment", "persona",
                      "positioning", "research_gap", "validation_question"]
    statement: str = Field(min_length=5, max_length=600)
    evidence_type: Literal["evidence", "inference", "hypothesis"]
    evidence_refs: list[str] = Field(default_factory=list, max_length=12)
    confidence: Literal["low", "medium", "high"] = "low"


class ResearchSynthesis(BaseModel):
    executive_summary: str = Field(min_length=10, max_length=1500)
    insights: list[InsightItem] = Field(min_length=1, max_length=30)
    limitations: list[str] = Field(default_factory=list, max_length=8)
    next_steps: list[str] = Field(default_factory=list, max_length=8)


# --------------------------------------------------------------- CampaignCraft
class CreativeConcept(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    big_idea: str = Field(min_length=5, max_length=600)
    core_message: str = Field(min_length=3, max_length=300)
    rationale: str = Field(min_length=5, max_length=600)
    grounded_in: list[str] = Field(default_factory=list, max_length=10)  # insight IDs


class StoryboardScene(BaseModel):
    beat: str = Field(max_length=120)
    visual: str = Field(max_length=400)
    audio_or_text: str = Field(default="", max_length=300)


class Storyboard(BaseModel):
    title: str = Field(max_length=120)
    format: str = Field(default="Instagram Reel", max_length=60)
    scenes: list[StoryboardScene] = Field(min_length=1, max_length=10)


class ChannelSuggestion(BaseModel):
    channel: str = Field(max_length=80)
    suggestion: str = Field(max_length=500)


class PublishItem(BaseModel):
    when: str = Field(max_length=80)
    channel: str = Field(max_length=80)
    format: str = Field(max_length=80)
    content: str = Field(max_length=400)


class CampaignPlan(BaseModel):
    strategy: str = Field(min_length=10, max_length=1500)
    core_message: str = Field(min_length=3, max_length=300)
    concepts: list[CreativeConcept] = Field(min_length=1, max_length=4)
    hooks: list[str] = Field(min_length=1, max_length=10)
    storyboards: list[Storyboard] = Field(default_factory=list, max_length=4)
    captions: list[str] = Field(default_factory=list, max_length=8)
    ctas: list[str] = Field(default_factory=list, max_length=6)
    channel_suggestions: list[ChannelSuggestion] = Field(default_factory=list, max_length=6)
    publishing_plan: list[PublishItem] = Field(default_factory=list, max_length=20)
    measurement: list[str] = Field(default_factory=list, max_length=8)
    assumptions: list[str] = Field(default_factory=list, max_length=8)


RUBRIC_CRITERIA = {
    "brand_alignment": "Does the concept fit the brand's positioning, voice and constraints?",
    "audience_relevance": "Does it speak to a need, motivation or problem in the approved audience insights?",
    "originality": "Is it distinctive rather than a generic template for this category?",
    "message_clarity": "Can someone seeing it for the first time state the message after one exposure?",
    "feasibility": "Can the brand produce and publish it with its stated time, budget and skills?",
    "kpi_alignment": "Does the concept plausibly drive the primary KPI (not just attention)?",
}
RUBRIC_SCALE = {
    1: "Weak: little or no fit, or a clear problem",
    2: "Partial: some fit but notable gaps",
    3: "Adequate: reasonable fit, unremarkable",
    4: "Strong: clear fit with minor gaps",
    5: "Excellent: clear fit and well supported by the brief",
}


class CriterionScore(BaseModel):
    score: int = Field(ge=1, le=5)
    rationale: str = Field(min_length=3, max_length=400)


class ConceptEvaluation(BaseModel):
    concept_index: int = Field(ge=0)
    brand_alignment: CriterionScore
    audience_relevance: CriterionScore
    originality: CriterionScore
    message_clarity: CriterionScore
    feasibility: CriterionScore
    kpi_alignment: CriterionScore
    risks: list[str] = Field(default_factory=list, max_length=5)


class EvaluationBatch(BaseModel):
    evaluations: list[ConceptEvaluation] = Field(min_length=1, max_length=4)


# ----------------------------------------------------------------- GrowthPilot
class NextAction(BaseModel):
    action: str = Field(min_length=5, max_length=400)
    hypothesis: str = Field(min_length=5, max_length=400)
    success_metric: str = Field(min_length=2, max_length=120)
    success_criterion: str = Field(min_length=3, max_length=300)
    suggested_design: Literal["randomized_ab", "observational"] = "observational"


class GrowthAnalysis(BaseModel):
    """Text fields may reference verified numbers ONLY through {{fact_id}} placeholders."""

    executive_summary: str = Field(min_length=10, max_length=1200)
    key_observations: list[str] = Field(min_length=1, max_length=8)
    business_implications: list[str] = Field(default_factory=list, max_length=6)
    possible_explanations: list[str] = Field(default_factory=list, max_length=6)
    missing_information: list[str] = Field(default_factory=list, max_length=8)
    recommended_investigations: list[str] = Field(default_factory=list, max_length=6)
    next_actions: list[NextAction] = Field(min_length=1, max_length=5)
    limitations: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("key_observations", "business_implications", "possible_explanations",
                     "missing_information", "recommended_investigations", "limitations")
    @classmethod
    def _non_empty_items(cls, v: list[str]) -> list[str]:
        return [s for s in (x.strip() for x in v) if s]


# ------------------------------------------------------- GrowthPilot briefing
class BriefingItem(BaseModel):
    """One statement. Numbers may appear ONLY as {{fact_id}} placeholders; fact_ids lists what it relies on."""

    text: str = Field(min_length=5, max_length=500)
    fact_ids: list[str] = Field(default_factory=list, max_length=8)


class ProposedExperiment(BaseModel):
    hypothesis: str = Field(min_length=5, max_length=400)
    design: Literal["randomized_ab", "observational"] = "randomized_ab"
    primary_metric: str = Field(min_length=2, max_length=120)
    rationale: str = Field(default="", max_length=400)
    fact_ids: list[str] = Field(default_factory=list, max_length=8)


class AnalyticsBriefing(BaseModel):
    key_observations: list[BriefingItem] = Field(min_length=1, max_length=8)
    potential_explanations: list[BriefingItem] = Field(default_factory=list, max_length=6)
    business_implications: list[BriefingItem] = Field(default_factory=list, max_length=6)
    recommended_investigations: list[BriefingItem] = Field(default_factory=list, max_length=6)
    proposed_experiments: list[ProposedExperiment] = Field(default_factory=list, max_length=5)
    limitations: list[str] = Field(default_factory=list, max_length=8)


# ------------------------------------------------------------------ decision-support recommendations (v0.3)
RECO_CATEGORIES = ("descriptive", "diagnostic", "predictive", "prescriptive")
EVIDENCE_TYPES = ("evidence", "inference", "hypothesis", "projection")


class Recommendation(BaseModel):
    """One decision-support recommendation. Numbers only as {{fact_id}} placeholders."""

    title: str = Field(min_length=3, max_length=120)
    category: Literal["descriptive", "diagnostic", "predictive", "prescriptive"]
    evidence_type: Literal["evidence", "inference", "hypothesis", "projection"]
    observation: str = Field(min_length=5, max_length=400)
    evidence: str = Field(min_length=5, max_length=400)
    fact_ids: list[str] = Field(min_length=1, max_length=10)
    interpretation: str = Field(min_length=5, max_length=400)
    recommended_action: str = Field(min_length=5, max_length=300)
    expected_impact: str = Field(min_length=5, max_length=300)
    assumptions: list[str] = Field(default_factory=list, max_length=5)
    confidence: Literal["low", "medium", "high"]
    risks: list[str] = Field(default_factory=list, max_length=5)
    validation_experiment: str = Field(min_length=5, max_length=300)
    success_metric: str = Field(min_length=3, max_length=160)
    priority: int = Field(ge=1, le=10)


class RecommendationSet(BaseModel):
    recommendations: list[Recommendation] = Field(min_length=1, max_length=6)
    limitations: list[str] = Field(default_factory=list, max_length=6)
