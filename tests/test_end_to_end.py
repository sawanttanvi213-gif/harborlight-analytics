"""The minimum acceptable workflow from the spec, run through real services and the real database,
using offline demo AI so no network is needed:

Create brand -> Upload research -> Approve an insight -> Generate campaign -> Save experiment ->
Upload performance data -> Generate grounded recommendation -> Save a learning.
"""

from src.mi import demo_data, travel_data
from src.mi.ai import services
from src.mi.ai.client import AIClient
from src.mi.analytics import kpis
from src.mi.analytics.validation import validate_performance_csv
from src.mi.reporting import brand_report_markdown, research_report_markdown
from src.mi.research_io import parse_research_csv
from tests.conftest import make_settings


def test_full_intelligence_loop(repo):
    ai = AIClient(make_settings(demo_ai=True))
    # 1. create brand
    brand_id = repo.create_brand(name="Loop Test Brand", category="Fictional cruise line", objectives="More completed bookings",
                                 voice="Warm", audience="First time cruisers", channels="Search, Email", constraints="Synthetic data")
    brand = repo.get_brand(brand_id)
    # 2. research upload + synthesis
    rows, _ = parse_research_csv(demo_data.read_sample(travel_data.TRAVEL_RESEARCH))
    ds_id = repo.add_research_dataset(brand_id, "Fictional feedback", "demo_fictional", rows)
    ds = repo.get_research_dataset(ds_id, brand_id)
    res = services.synthesize_research(ai, brand, ds["rows"])
    repo.add_insights(brand_id, ds_id, [i.model_dump() for i in res.data.insights], res.source)
    repo.save_report(brand_id, ds_id, {"executive_summary": res.data.executive_summary, "limitations": res.data.limitations,
                                      "next_steps": res.data.next_steps}, res.source)
    proposed = repo.list_insights(brand_id)
    assert proposed and all(i["status"] == "proposed" for i in proposed)
    assert repo.list_insights(brand_id, status="approved") == []  # nothing flows downstream before review
    # 3. approve an evidence-backed insight (with a human edit)
    evidence_insight = next(i for i in proposed if i["evidence_type"] == "evidence")
    repo.update_insight(evidence_insight["id"], brand_id, statement=evidence_insight["statement"] + " (reviewed)", status="approved")
    approved = repo.list_insights(brand_id, status="approved")
    assert len(approved) == 1
    # 4. generate + approve campaign grounded in the approved insight
    brief = {"objective": brand["objectives"], "audience": brand["audience"], "channels": brand["channels"],
             "duration_days": 21, "posts_per_week": 2, "primary_kpi": "Completed bookings", "campaign_concept": "Know the full price first."}
    plan = services.generate_campaign(ai, brand, brief, approved, [], [])
    assert plan.data.concepts[0].grounded_in == [approved[0]["id"]] and plan.source == "demo"
    cid = repo.create_campaign(brand_id, "21-day push", brief, [("insight", approved[0]["id"])])
    out = plan.data.model_dump() | {"selected_concept_index": 0}
    repo.update_campaign(cid, brand_id, output=out, ai_source=plan.source, status="approved")
    # 5. save experiment
    eid = repo.create_experiment(brand_id, campaign_id=cid, hypothesis="Showing the full price early is associated with more completed bookings",
                                 design_type="observational", primary_kpi="Completed bookings", observation_period="21 days")
    # 6. upload performance data
    text = demo_data.read_sample(demo_data.SYNTHETIC_PERF)
    df, rep = validate_performance_csv(text)
    pid = repo.add_perf_dataset(brand_id, "Synthetic sample", "demo_synthetic", text, rep.to_dict(), rep.rows_used, cid, eid)
    # 7. grounded recommendation
    facts = kpis.build_facts(df)
    analysis = services.analyze_performance(ai, brand, facts, objective=brand["objectives"])
    g = analysis.extra["grounding"]
    assert g.unknown_fact_ids == [] and g.untraced_numbers == []
    aid = repo.save_analysis(brand_id, pid, facts, analysis.data.model_dump(), g.to_dict(), analysis.source,
                             campaign_id=cid, experiment_id=eid)
    # 8. recommendation -> growth experiment -> learning -> back into a new campaign
    fields = services.experiment_fields_from_action(analysis.data.next_actions[0].model_dump(), facts)
    gx = repo.create_experiment(brand_id, origin="growth_pilot", source_analysis_id=aid, **fields)
    lid = repo.add_learning(brand_id, "Reviewed: test the offer before moving budget.", analysis_id=aid, experiment_id=gx, campaign_id=cid)
    cid2 = repo.create_campaign(brand_id, "Next round", brief, [("insight", approved[0]["id"]), ("learning", lid), ("experiment", gx)])

    # Traceability across every stage, via persistent IDs
    trace = repo.trace_campaign(cid, brand_id)
    assert [i["id"] for i in trace["insights"]] == [approved[0]["id"]]
    assert [e["id"] for e in trace["experiments"]] == [eid]
    assert [a["id"] for a in trace["analyses"]] == [aid]
    assert repo.get_perf_dataset(pid, brand_id)["experiment_id"] == eid
    assert repo.get_experiment(gx, brand_id)["source_analysis_id"] == aid
    t2 = repo.trace_campaign(cid2, brand_id)
    assert [l["id"] for l in t2["learnings"]] == [lid] and repo.campaign_context(cid2, "experiment") == [gx]
    assert all(x.split("_")[0] in {"brd", "rds", "ins", "cmp", "exp", "pfd", "ana", "lrn"} for x in [brand_id, ds_id, cid, eid, pid, aid, lid])

    # Reports reflect the saved, reviewed state
    md = brand_report_markdown(repo, brand_id)
    assert "(reviewed)" in md and aid in md and lid in md and "Not generated" not in md
    full = services.build_report(repo.latest_report(brand_id)["content"], repo.list_insights(brand_id), ds["rows"])
    report_md = research_report_markdown(brand, full)
    for heading in ["1. Executive summary", "Customer needs and motivations", "Audience segments", "Customer pain points",
                    "Positioning opportunities", "Supporting evidence", "Research limitations", "Recommended next steps"]:
        assert heading in report_md
