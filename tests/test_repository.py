import pytest

from src.mi.db import connect, init_db
from src.mi.demo_data import seed_demo_brands
from src.mi.repositories import Repository


def _insight(repo, brand, text="Customers want personal gifts", status="approved"):
    ids = repo.add_insights(brand, None, [{"category": "need", "statement": text, "evidence_type": "evidence",
                                           "evidence_refs": ["R001"], "confidence": "low"}], "openai")
    repo.update_insight(ids[0], brand, status=status)
    return ids[0]


def test_persistence_survives_reopening_database(tmp_path):
    path = tmp_path / "t.sqlite3"
    conn = connect(path)
    init_db(conn)
    r = Repository(conn)
    bid = r.create_brand(name="Persist Co", objectives="Grow")
    iid = _insight(r, bid)
    conn.close()
    r2 = Repository(connect(path))
    assert r2.get_brand(bid)["name"] == "Persist Co"
    assert r2.get_insight(iid, bid)["status"] == "approved"


def test_only_the_fictional_brand_is_seeded_once_with_its_data(repo):
    ids1 = seed_demo_brands(repo)
    ids2 = seed_demo_brands(repo)
    assert ids1 == ids2 and len(repo.list_brands()) == 1
    w = repo.brand_by_name("Harborlight Voyages (fictional)")
    assert w["is_demo"] and w["measurement_profile"] == "travel"
    assert "(fictional)" in w["name"] and "no affiliation" in w["constraints"].lower()   # internal name keeps the tag
    assert repo.list_perf_datasets(w["id"]) and len(repo.list_analytics_datasets(w["id"])) == 5
    assert repo.brand_by_name("Tananyarns") is None and repo.brand_by_name("Tantasticc") is None


def test_brand_requires_name_and_edit_roundtrip(repo):
    with pytest.raises(ValueError):
        repo.create_brand(name="  ")
    bid = repo.create_brand(name="X", voice="a")
    repo.update_brand(bid, voice="b", offering="o")
    b = repo.get_brand(bid)
    assert b["voice"] == "b" and b["offering"] == "o"


def test_brand_separation_for_every_record_type(repo, brand_a, brand_b):
    ia = _insight(repo, brand_a)
    cid = repo.create_campaign(brand_a, "Camp A", {"primary_kpi": "x"}, [("insight", ia)])
    eid = repo.create_experiment(brand_a, campaign_id=cid, hypothesis="h", design_type="observational")
    pid = repo.add_perf_dataset(brand_a, "d", "demo_synthetic", "csv", {"x": 1}, 1)
    aid = repo.save_analysis(brand_a, pid, {}, {}, {}, "demo")
    lid = repo.add_learning(brand_a, "learned", analysis_id=aid)
    assert repo.list_insights(brand_b) == [] and repo.list_campaigns(brand_b) == []
    assert repo.list_experiments(brand_b) == [] and repo.list_perf_datasets(brand_b) == []
    assert repo.list_analyses(brand_b) == [] and repo.list_learnings(brand_b) == []
    # direct id lookups through the wrong brand return nothing
    assert repo.get_insight(ia, brand_b) is None and repo.get_campaign(cid, brand_b) is None
    assert repo.get_experiment(eid, brand_b) is None and repo.get_analysis(aid, brand_b) is None
    assert lid and len(repo.list_experiments()) == 1


def test_campaign_links_to_research_insights(repo, brand_a):
    i1, i2 = _insight(repo, brand_a, "one"), _insight(repo, brand_a, "two")
    cid = repo.create_campaign(brand_a, "C", {"k": 1}, [("insight", i1), ("insight", i2)])
    assert sorted(repo.campaign_context(cid, "insight")) == sorted([i1, i2])
    repo.set_campaign_context(cid, brand_a, [("insight", i1)])
    assert repo.campaign_context(cid, "insight") == [i1]
    t = repo.trace_campaign(cid, brand_a)
    assert [i["id"] for i in t["insights"]] == [i1]


def test_campaign_cannot_link_another_brands_insight(repo, brand_a, brand_b):
    foreign = _insight(repo, brand_b)
    with pytest.raises(ValueError, match="does not belong"):
        repo.create_campaign(brand_a, "C", {}, [("insight", foreign)])
    with pytest.raises(ValueError):
        repo.create_campaign(brand_a, "C", {}, [("bogus", foreign)])


def test_experiment_links_to_campaign_and_validates(repo, brand_a, brand_b):
    cid = repo.create_campaign(brand_a, "C", {})
    eid = repo.create_experiment(brand_a, campaign_id=cid, hypothesis="Reels beat static", design_type="randomized_ab",
                                 primary_kpi="inquiries")
    assert repo.get_experiment(eid, brand_a)["campaign_id"] == cid
    assert [e["id"] for e in repo.list_experiments(brand_a, campaign_id=cid)] == [eid]
    with pytest.raises(ValueError):
        repo.create_experiment(brand_b, campaign_id=cid, hypothesis="x", design_type="observational")  # wrong brand
    with pytest.raises(ValueError):
        repo.create_experiment(brand_a, hypothesis="x", design_type="causal")
    with pytest.raises(ValueError):
        repo.create_experiment(brand_a, hypothesis=" ", design_type="observational")
    repo.update_experiment(eid, brand_a, status="running")
    assert repo.get_experiment(eid, brand_a)["status"] == "running"
    with pytest.raises(ValueError):
        repo.update_experiment(eid, brand_a, status="bogus")


def test_growth_experiment_and_learning_flow_back_to_campaign_context(repo, brand_a):
    pid = repo.add_perf_dataset(brand_a, "d", "demo_synthetic", "csv", {}, 1)
    aid = repo.save_analysis(brand_a, pid, {}, {"x": 1}, {}, "demo")
    eid = repo.create_experiment(brand_a, hypothesis="h", design_type="observational", origin="growth_pilot", source_analysis_id=aid)
    lid = repo.add_learning(brand_a, "Email converts best", analysis_id=aid, experiment_id=eid)
    ins = _insight(repo, brand_a)
    cid = repo.create_campaign(brand_a, "Next", {}, [("insight", ins), ("learning", lid), ("experiment", eid)])
    t = repo.trace_campaign(cid, brand_a)
    assert [l["id"] for l in t["learnings"]] == [lid]
    assert [e["origin"] for e in repo.list_experiments(brand_a, origin="growth_pilot")] == ["growth_pilot"]
    assert repo.get_analysis(aid, brand_a)["analysis"] == {"x": 1}


def test_insight_edit_and_status_rules(repo, brand_a):
    iid = _insight(repo, brand_a, "orig", status="proposed")
    repo.update_insight(iid, brand_a, statement="edited", status="approved")
    i = repo.get_insight(iid, brand_a)
    assert i["statement"] == "edited" and i["original_statement"] == "orig" and i["status"] == "approved"
    with pytest.raises(ValueError):
        repo.update_insight(iid, brand_a, status="maybe")


def test_campaign_status_validation_and_output_persist(repo, brand_a):
    cid = repo.create_campaign(brand_a, "C", {"a": 1})
    repo.update_campaign(cid, brand_a, output={"strategy": "s"}, status="approved", ai_source="demo")
    c = repo.get_campaign(cid, brand_a)
    assert c["output"] == {"strategy": "s"} and c["status"] == "approved" and c["brief"] == {"a": 1}
    with pytest.raises(ValueError):
        repo.update_campaign(cid, brand_a, status="launched")


def test_latest_evaluation_wins_and_human_overrides(repo, brand_a):
    cid = repo.create_campaign(brand_a, "C", {})
    repo.save_evaluation(cid, 0, {"s": 1}, "openai")
    repo.save_evaluation(cid, 0, {"s": 2}, "human")
    assert repo.latest_evaluations(cid)[0]["source"] == "human"


def test_empty_learning_rejected(repo, brand_a):
    with pytest.raises(ValueError):
        repo.add_learning(brand_a, "  ")


def test_token_usage_logging(repo):
    repo.log_ai_call("t", "m", "openai", 10, 5)
    repo.log_ai_call("t", "demo", "demo", 0, 0)
    assert repo.token_totals() == {"calls": 1, "prompt_tokens": 10, "completion_tokens": 5}
