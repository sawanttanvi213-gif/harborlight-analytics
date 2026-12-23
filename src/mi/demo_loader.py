"""One-click loaders for the FICTIONAL demo datasets. Every dataset is saved with source_label 'demo_synthetic' (or
'demo_fictional' for research text) so it is badged as synthetic wherever it appears.

Brand separation: travel samples load only into a brand with the 'travel' measurement profile.
"""

from __future__ import annotations

from . import demo_data, travel_data
from .analytics import abtest
from .analytics.datasets import validate_dataset
from .analytics.validation import validate_performance_csv
from .repositories import Repository
from .research_io import parse_research_csv

TRAVEL_DATASETS = [
    ("journey", travel_data.TRAVEL_JOURNEY, "Booking journey"),
    ("cohort", travel_data.TRAVEL_COHORT, "Customer cohorts"),
    ("offer", travel_data.TRAVEL_OFFER, "Offer performance"),
    ("experiment", travel_data.TRAVEL_EXPERIMENT, "Experiment results"),
]
CLICK_NAME = "Session clickstream 2025 sample"
CAMPAIGN_NAME = "Travel campaign performance 2024-2025"
RESEARCH_NAME = "Traveller feedback for Harborlight Voyages"

EXPERIMENT_PLANS = [
    {"key": "EXP-CABIN-COMPARE", "title": "Cabin comparison table redesign (EXP-CABIN-COMPARE)",
     "hypothesis": "A side-by-side cabin comparison table increases the share of visitors at Compare cabins who start a booking.",
     "control_concept": "Current one-cabin-at-a-time layout.", "alternative_concept": "Side-by-side comparison table.",
     "design_type": "randomized_ab", "primary_kpi": "Start-booking rate among visitors reaching Compare cabins",
     "guardrail_metrics": "Booking completion rate, average booking value",
     "measurement_method": "Visitors are randomly assigned 50/50 at their first visit to Compare cabins.",
     "observation_period": "28 days", "expected_learning": "Whether cabin comparison is a source of friction.",
     "status": "completed",
     "business_problem": "About half of visitors who reach Compare cabins leave before reviewing an offer.",
     "baseline_rate": 0.23, "mde": 0.02, "mde_type": "absolute", "alpha": 0.05, "power": 0.8,
     "daily_eligible_units": 440.0, "practical_threshold": 0.01,
     "stopping_criteria": "Run 5 full weeks or until 7,157 units per arm, whichever is later. No early stopping for "
                          "significance; stop early only if booking completion drops by more than 1 pp."},
    {"key": "EXP-LOYALTY-EMAIL", "title": "Loyalty offer email: openers vs non-openers (EXP-LOYALTY-EMAIL)",
     "hypothesis": "Returning customers who open the loyalty email are associated with a higher booking rate.",
     "control_concept": "Emailed, did not open.", "alternative_concept": "Emailed and opened.",
     "design_type": "observational", "primary_kpi": "Booking within 14 days",
     "guardrail_metrics": "Unsubscribe rate, discount cost",
     "measurement_method": "Compare openers with non-openers. No random assignment: openers self-select.",
     "observation_period": "28 days", "expected_learning": "Whether a randomized holdout test is worth running.",
     "status": "completed"},
    {"key": "EXP-FAMILY-BANNER", "title": "Family Package banner pilot (EXP-FAMILY-BANNER)",
     "hypothesis": "A Family Package banner on family itineraries is associated with more completed bookings.",
     "control_concept": "No banner.", "alternative_concept": "Family Package banner.",
     "design_type": "randomized_ab", "primary_kpi": "Completed booking rate",
     "guardrail_metrics": "Average booking value",
     "measurement_method": "Visitors are randomly assigned 50/50 on family itinerary pages (pilot).",
     "observation_period": "7 days", "expected_learning": "Whether a full-size test is feasible.",
     "status": "completed",
     "business_problem": "Family itineraries have high browse rates but few completed bookings.",
     "stopping_criteria": "Pilot: 7 days to check tracking and feasibility only. Not powered to detect an effect."},
]


def load_travel_demo(repo: Repository, brand_id: str) -> dict:
    """Idempotently load the full fictional travel case into a travel-profile brand. Returns created IDs."""
    brand = repo.get_brand(brand_id)
    if brand is None:
        raise ValueError("Brand not found.")
    if brand.get("measurement_profile") != "travel":
        raise ValueError("The fictional travel sample can only be loaded into a brand with the travel measurement "
                         "profile (for example 'Harborlight Voyages (fictional)'). This keeps brand data separate.")
    created: dict[str, str] = {}
    if not any(d["name"] == CAMPAIGN_NAME for d in repo.list_perf_datasets(brand_id)):
        text = demo_data.read_sample(travel_data.TRAVEL_CAMPAIGN)
        _, rep = validate_performance_csv(text)
        created["campaign"] = repo.add_perf_dataset(brand_id, CAMPAIGN_NAME, "demo_synthetic", text, rep.to_dict(),
                                                    rep.rows_used)
    existing = {(d["kind"], d["name"]) for d in repo.list_analytics_datasets(brand_id)}
    for kind, filename, name in TRAVEL_DATASETS:
        if (kind, name) in existing:
            continue
        text = demo_data.read_sample(filename)
        clean, rep = validate_dataset(kind, text)
        if clean is None:
            raise ValueError(f"The bundled {name} failed validation: {'; '.join(rep.errors)}")
        created[kind] = repo.add_analytics_dataset(brand_id, kind, name, "demo_synthetic", text, rep.to_dict(), rep.rows_used)
    if ("clickstream", CLICK_NAME) not in existing:
        from . import travel_clickstream
        from .analytics.clickstream import validate_clickstream
        text = demo_data.read_sample(travel_clickstream.CLICK_FILE)
        clean, rep = validate_clickstream(text)
        if clean is None:
            raise ValueError(f"The bundled {CLICK_NAME} failed validation: {'; '.join(rep.errors)}")
        created["clickstream"] = repo.add_analytics_dataset(brand_id, "clickstream", CLICK_NAME, "demo_synthetic", text,
                                                            rep.to_dict(), rep.rows_used)
    if not any(d["name"] == RESEARCH_NAME for d in repo.list_research_datasets(brand_id)):
        rows, _ = parse_research_csv(demo_data.read_sample(travel_data.TRAVEL_RESEARCH))
        created["research"] = repo.add_research_dataset(brand_id, RESEARCH_NAME, "demo_fictional", rows)
    titles = {e["title"] for e in repo.list_experiments(brand_id)}
    for plan in EXPERIMENT_PLANS:
        if plan["title"] in titles:
            continue
        fields = {k: v for k, v in plan.items() if k != "key"}
        if fields.get("baseline_rate") and fields.get("mde"):
            ss = abtest.sample_size_per_arm(fields["baseline_rate"], fields["mde"], fields["alpha"], fields["power"],
                                            fields["mde_type"])
            fields["required_sample_per_arm"] = ss["control_n"]
            fields["expected_duration_days"] = abtest.duration_days(ss["total_n"], fields["daily_eligible_units"])
        created[plan["key"]] = repo.create_experiment(brand_id, origin="growth_pilot", **fields)
    return created


def plan_for_key(repo: Repository, brand_id: str, key: str) -> dict | None:
    return next((e for e in repo.list_experiments(brand_id) if f"({key})" in e["title"]), None)


def run_offline_travel_workflow(repo: Repository, ai) -> dict:
    """Run the whole fictional travel workflow without a person, using the labelled offline demo generators.

    Used by scripts/travel_demo_workflow.py and the end-to-end test. Steps that need human judgment are left for a
    person: insights are approved only where the demo marks them as evidence, experiment decisions stay 'undecided',
    and no learning is saved from the briefing.
    """
    from .ai import services
    from .analytics import abtest
    from .analytics.bundle import compute_bundle, dataset_frame

    brand = repo.brand_by_name(travel_data.TRAVEL_BRAND["name"])
    if brand is None:
        raise ValueError("Seed the demo brands first.")
    bid = brand["id"]
    load_travel_demo(repo, bid)
    ds = next(d for d in repo.list_research_datasets(bid) if d["name"] == RESEARCH_NAME)
    syn = services.synthesize_research(ai, brand, ds["rows"])
    repo.add_insights(bid, ds["id"], [i.model_dump() for i in syn.data.insights], syn.source)
    for i in [i for i in repo.list_insights(bid) if i["evidence_type"] == "evidence"][:3]:
        repo.update_insight(i["id"], bid, status="approved")
    approved = repo.list_insights(bid, status="approved")
    brief = {"objective": brand["objectives"], "audience": brand["audience"], "voice": brand["voice"],
             "channels": brand["channels"], "constraints": brand["constraints"], "campaign_concept": brand["campaign_concept"],
             "duration_days": 28, "posts_per_week": 3, "primary_kpi": "Booking conversion rate (bookings / visitors)"}
    plan = services.generate_campaign(ai, brand, brief, approved, [], [])
    cid = repo.create_campaign(bid, "Compare cabins with confidence", brief, [("insight", i["id"]) for i in approved])
    repo.update_campaign(cid, bid, output=plan.data.model_dump(), ai_source=plan.source)
    exp_ds = repo.latest_analytics_dataset(bid, "experiment")
    results = {}
    for key, arms in abtest.results_from_rows(dataset_frame(exp_ds)).items():
        exp = plan_for_key(repo, bid, key)
        res = abtest.analyze_ab(arms["control"]["units"], arms["control"]["conversions"], arms["treatment"]["units"],
                                arms["treatment"]["conversions"], exp["design_type"])
        results[key] = repo.save_experiment_result(bid, exp["id"], "demo_synthetic", res.to_dict())
    bundle = compute_bundle(repo, bid)
    facts = bundle.facts()
    brief_res = services.brief_analytics(ai, brand, facts, bundle.data_labels)
    brf = repo.save_briefing(bid, {"window": [str(w) for w in bundle.window], "data_labels": bundle.data_labels},
                             facts, brief_res.data, brief_res.extra["validation"], brief_res.source)
    return {"brand_id": bid, "approved_insights": len(approved), "campaign_id": cid, "experiment_results": results,
            "briefing_id": brf, "facts": len(facts), "rejected_statements": len(brief_res.extra["validation"]["rejected"]),
            "window": bundle.window, "cohort_checks": bundle.cohort_checks}
