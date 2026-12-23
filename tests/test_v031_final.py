"""Walkthrough order, analytics levels, and reviewed recommendations in the report."""

from src.mi import reporting
from src.mi.db import connect, init_db
from src.mi.pages import executive
from src.mi.repositories import Repository


def test_walkthrough_has_eight_steps_on_real_pages_in_story_order():
    from pathlib import Path
    from src.mi import story
    assert story.PAGE_KEYS[0] == "Overview" and len(story.STEPS) == 9
    app_src = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
    for key in story.PAGE_KEYS:
        assert f'"{key}":' in app_src, key
    assert [s[1] for s in story.STEPS][1:3] == ["1. Customer research", "2. Campaign plan"]
    assert "not measured impact" in story.STEPS[6][3]
    assert story.neighbours("Overview") == (None, "ConsumerMind AI")
    assert story.neighbours("Reports") == ("Executive Overview", None)


def test_three_analytics_levels_are_labelled():
    assert executive.LEVELS[1].startswith("Descriptive")
    assert executive.LEVELS[3] == "Predictive"
    assert executive.LEVELS[4] == "Prescriptive"


def _rec():
    return {"title": "Test the booking form", "category": "funnel", "evidence_type": "observed", "priority": "high",
            "observation": "Completion abandonment is {{funnel.largest_relative_rate}}.",
            "evidence": "Funnel table.", "fact_ids": ["funnel.largest_relative_rate"],
            "interpretation": "Form length may add friction.", "recommended_action": "Run an A/B test of a shorter form.",
            "expected_impact": "Projected, see the simulator.", "assumptions": ["Traffic stable"], "confidence": "medium",
            "risks": ["Novelty effect"], "validation_experiment": "Two-arm test at booking start.",
            "success_metric": "Booking completion rate.", "approval_status": "pending_review",
            "fact_values": {"funnel.largest_relative_rate": "67.63%"}}


def test_report_includes_reviewed_recommendation_with_traceable_values():
    conn = connect(":memory:")
    init_db(conn)
    repo = Repository(conn)
    bid = repo.create_brand(name="Report brand")
    other = repo.create_brand(name="Other brand")
    rid = repo.save_recommendations(bid, None, [_rec()], "demo")[0]
    repo.save_recommendations(other, None, [dict(_rec(), title="Other brand only")], "demo")
    md = reporting.brand_report_markdown(repo, bid)
    assert "WAITING FOR REVIEW" in md and "67.63%" in md and "{{" not in md
    repo.review_recommendation(rid, bid, "approved", "Agreed; schedule the test for Q2.")
    md = reporting.brand_report_markdown(repo, bid)
    assert "APPROVED" in md and "schedule the test for Q2" in md
    assert "Hypothesis (not proven): Form length may add friction." in md
    assert "`funnel.largest_relative_rate` = 67.63%" in md
    assert "rule based, not AI" in md
    assert "Other brand only" not in md          # brand isolation
