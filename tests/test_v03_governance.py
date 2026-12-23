"""v0.3 governance: recommendation validation, approval persistence, decision audit trail, migration safety."""

import sqlite3

import pytest

from src.mi.ai import services
from src.mi.ai.client import AIClient
from src.mi.db import SCHEMA_VERSION, connect, init_db
from src.mi.models import RecommendationSet
from src.mi.repositories import ALL_DECISION_LABELS, DECISIONS, Repository
from tests.conftest import make_settings

FACTS = {"funnel.largest_relative_rate": {"label": "x", "value": 0.67, "kind": "pct", "display": "67.00%"},
         "scenario.completion_1pp_revenue": {"label": "y", "value": 552229.9, "kind": "currency", "display": "$552,229.90"}}


def _rec(**over):
    base = dict(title="Test checkout", category="prescriptive", evidence_type="projection",
                observation="Abandonment at completion is {{funnel.largest_relative_rate}}.", evidence="Funnel counts.",
                fact_ids=["funnel.largest_relative_rate"], interpretation="High intent step; cause unknown.",
                recommended_action="Run a randomized checkout test.",
                expected_impact="Projection: about {{scenario.completion_1pp_revenue}} per +1 pp.", confidence="medium",
                validation_experiment="50/50 randomized test.", success_metric="Completion rate", priority=1)
    base.update(over)
    return base


def _validate(*recs):
    return services.validate_recommendations(RecommendationSet(recommendations=list(recs)), FACTS)


def test_valid_recommendation_accepted_pending_review():
    acc, rep = _validate(_rec())
    assert len(acc) == 1 and acc[0]["approval_status"] == "pending_review" and not rep["rejected"]
    assert set(acc[0]["fact_ids"]) == {"funnel.largest_relative_rate", "scenario.completion_1pp_revenue"}


@pytest.mark.parametrize("over,reason", [
    ({"observation": "Abandonment is 67% at completion."}, "number"),
    ({"observation": "Rate {{made.up}} at completion."}, "unknown fact"),
    ({"interpretation": "Abandonment is caused by the long form."}, "causal"),
    ({"expected_impact": "About {{scenario.completion_1pp_revenue}} per +1 pp."}, "projection"),
    ({"fact_ids": ["not.a.fact"], "observation": "Abandonment is high.", "expected_impact": "Projection: more bookings."},
     "no verified fact"),
])
def test_unsupported_recommendations_rejected(over, reason):
    acc, rep = _validate(_rec(**over))
    assert acc == [] and reason in rep["rejected"][0]["reason"]


def test_offline_recommendations_labelled_and_grounded():
    ai = AIClient(make_settings(demo_ai=True))
    facts = {**FACTS, "funnel.largest_absolute_step": {"label": "a", "value": None, "kind": "text", "display": "Landing to Browse"},
             "funnel.largest_relative_step": {"label": "b", "value": None, "kind": "text", "display": "Start to Complete"},
             "scenario.completion_1pp_bookings": {"label": "c", "value": 208.7, "kind": "number", "display": "208.70"}}
    out = services.recommend(ai, {"name": "B"}, facts, ["synthetic"])
    assert out.source == "demo" and out.data and not out.extra["validation"]["rejected"]
    assert "Rule-based summary" in out.data[0]["observation"]


def test_no_key_and_no_demo_fails_gracefully():
    ai = AIClient(make_settings(demo_ai=False))
    with pytest.raises(Exception) as e:
        services.recommend(ai, {"name": "B"}, FACTS, [])
    assert "API key" in str(e.value)


def test_recommendation_review_persists_and_is_brand_scoped(repo, brand_a, brand_b):
    ids = repo.save_recommendations(brand_a, None, [_rec()], "demo")
    with pytest.raises(ValueError):
        repo.review_recommendation(ids[0], brand_a, "approved", "")          # note required
    with pytest.raises(ValueError):
        repo.review_recommendation(ids[0], brand_b, "approved", "ok")        # other brand
    repo.review_recommendation(ids[0], brand_a, "approved", "Evidence is solid; test first.")
    r = repo.list_recommendations(brand_a)[0]
    assert r["status"] == "approved" and r["reviewed_at"] and r["content"]["title"] == "Test checkout"
    assert repo.list_recommendations(brand_b) == []


def test_decision_audit_trail_keeps_every_change(repo, brand_a):
    eid = repo.create_experiment(brand_a, origin="campaign", title="T", hypothesis="H h h h h", design_type="randomized_ab")
    stats = {"design_type": "randomized_ab", "control_units": 100, "control_conversions": 10, "treatment_units": 100,
             "treatment_conversions": 12, "alpha": 0.05}
    rid = repo.save_experiment_result(brand_a, eid, "manual_entry", stats, "continue_as_planned", "Plan not reached.")
    repo.update_experiment_decision(rid, brand_a, "inconclusive", "Reached plan; interval includes zero.")
    log = repo.decision_log(brand_a, rid)
    assert [e["decision"] for e in log] == ["continue_as_planned", "inconclusive"]
    with pytest.raises(ValueError):
        repo.update_experiment_decision(rid, brand_a, "adopt_treatment", "legacy values cannot be chosen")


def test_new_decision_set_and_legacy_labels():
    assert set(DECISIONS) == {"undecided", "roll_out", "do_not_roll_out", "continue_as_planned", "redesign_rerun",
                              "inconclusive"}
    assert "adopt_treatment" in ALL_DECISION_LABELS     # v0.2 rows stay readable


def test_experiment_plan_fields_persist(repo, brand_a):
    eid = repo.create_experiment(brand_a, origin="growth_pilot", title="Plan", hypothesis="H h h h h",
                                 design_type="randomized_ab", baseline_rate=0.23, mde=0.02, alpha=0.05, power=0.8,
                                 required_sample_per_arm=7157, stopping_criteria="Fixed horizon.")
    e = repo.get_experiment(eid, brand_a)
    assert e["required_sample_per_arm"] == 7157 and e["baseline_rate"] == 0.23 and e["mde_type"] == "absolute"


def test_v2_database_migrates_without_data_loss(tmp_path):
    path = tmp_path / "old.sqlite3"
    conn = connect(str(path))
    init_db(conn)
    r = Repository(conn)
    bid = r.create_brand(name="Keep me")
    eid = r.create_experiment(bid, origin="campaign", title="Old", hypothesis="H h h h h", design_type="observational")
    conn.execute("DROP TABLE experiment_decision_log")
    conn.execute("DROP TABLE recommendations")
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    conn.close()
    conn2 = connect(str(path))
    init_db(conn2)
    r2 = Repository(conn2)
    assert r2.get_brand(bid)["name"] == "Keep me" and r2.get_experiment(eid, bid)["title"] == "Old"
    assert conn2.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    tables = {row[0] for row in conn2.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"experiment_decision_log", "recommendations"} <= tables
