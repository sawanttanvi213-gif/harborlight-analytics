"""Invalid CSVs, brand isolation, SQLite persistence and migration, AI briefing validation."""

import sqlite3

import pandas as pd
import pytest

from src.mi import demo_data, demo_loader, travel_data
from src.mi.ai import services
from src.mi.ai.client import AIClient
from src.mi.analytics.abtest import analyze_ab
from src.mi.analytics.bundle import compute_bundle
from src.mi.analytics.datasets import validate_dataset
from src.mi.db import connect, init_db, migrate
from src.mi.models import AnalyticsBriefing
from src.mi.repositories import Repository

from .conftest import make_settings

JOURNEY_HEAD = "week_start,channel,customer_type,offer_type,landing_page,browse_itineraries,compare_cabins,review_offer,start_booking,complete_booking\n"


# -------------------------------------------------------------- invalid CSVs
@pytest.mark.parametrize("kind", ["journey", "cohort", "offer", "experiment"])
def test_wrong_file_type_is_a_blocking_error(kind):
    df, rep = validate_dataset(kind, "foo,bar\n1,2\n")
    assert df is None and rep.errors and "Missing required column" in rep.errors[0]


def test_unreadable_and_header_only_csvs():
    df, rep = validate_dataset("journey", JOURNEY_HEAD)
    assert df is None and "no data rows" in rep.errors[0]
    df, rep = validate_dataset("journey", 'a,"b\n1,2,3,"""\n')
    assert df is None and rep.errors


def test_journey_rows_that_grow_or_go_negative_are_excluded():
    text = JOURNEY_HEAD + ("2025-01-06,Email,first_time,No Offer,100,50,25,10,5,2\n"
                           "2025-01-06,Email,returning,No Offer,100,120,25,10,5,2\n"      # stage grows
                           "2025-01-06,Search,first_time,No Offer,100,50,-1,10,5,2\n"     # negative
                           "2025-01-06,Email,first_time,No Offer,100,50,25,10,5,2\n"      # duplicate key
                           "2025-01-06,Email,visitor,No Offer,100,50,25,10,5,2\n"         # bad customer_type
                           "not-a-date,Email,first_time,Early Booking,100,50,25,10,5,2\n")
    df, rep = validate_dataset("journey", text)
    assert rep.rows_used == 1 and rep.rows_excluded == 5
    w = " ".join(rep.warnings)
    assert "cannot grow" in w and "negative" in w and "duplicate" in w and "outside" in w and "unreadable" in w


def test_cohort_booking_before_first_booking_is_excluded():
    text = ("booking_id,booking_date,customer_id,customer_first_booking_date,channel,offer_type,revenue\n"
            "B1,2025-01-10,C1,2025-01-10,Email,No Offer,100\n"
            "B2,2025-01-05,C2,2025-02-01,Email,No Offer,100\n"
            "B1,2025-01-11,C3,2025-01-11,Email,No Offer,100\n")
    df, rep = validate_dataset("cohort", text)
    assert rep.rows_used == 1 and "before the customer's first booking" in " ".join(rep.warnings)


def test_experiment_rules():
    df, rep = validate_dataset("experiment", "experiment_key,variant,units,conversions\nE1,control,100,120\nE1,treatment,100,5\nE1,other,10,1\n")
    assert rep.rows_used == 1 and "more conversions than units" in " ".join(rep.warnings)
    df, rep = validate_dataset("experiment", "experiment_key,variant,visitors,converted\nE1,control,100,10\nE1,treatment,100,12\n")
    assert rep.rows_used == 2 and list(df["units"]) == [100, 100]          # aliases accepted


def test_bundled_synthetic_files_all_validate_cleanly():
    for kind, filename, _ in demo_loader.TRAVEL_DATASETS:
        df, rep = validate_dataset(kind, demo_data.read_sample(filename))
        assert df is not None and rep.rows_excluded == 0, (kind, rep.warnings)
        assert (df["data_label"] == "synthetic_fictional").all()


def test_synthetic_generation_is_reproducible():
    a = travel_data.simulate()[travel_data.TRAVEL_EXPERIMENT]
    b = travel_data.simulate()[travel_data.TRAVEL_EXPERIMENT]
    pd.testing.assert_frame_equal(a, b)
    assert demo_data.read_sample(travel_data.TRAVEL_EXPERIMENT).replace("\r\n", "\n") == a.to_csv(index=False).replace("\r\n", "\n")


# ------------------------------------------------------------- brand metrics
# ------------------------------------------------------------ brand isolation
def test_analytics_datasets_are_scoped_to_their_brand(repo, brand_a, brand_b):
    did = repo.add_analytics_dataset(brand_a, "journey", "A journey", "user_upload", "x", {"errors": []}, 1)
    assert repo.get_analytics_dataset(did, brand_b) is None
    assert repo.list_analytics_datasets(brand_b) == []
    assert repo.latest_analytics_dataset(brand_a, "journey")["id"] == did
    with pytest.raises(ValueError):
        repo.add_analytics_dataset(brand_a, "not_a_kind", "x", "user_upload", "x", {}, 1)


def test_travel_sample_only_loads_into_a_travel_brand(repo, brand_a):
    with pytest.raises(ValueError, match="travel measurement profile"):
        demo_loader.load_travel_demo(repo, brand_a)
    assert repo.list_perf_datasets(brand_a) == [] and repo.list_analytics_datasets(brand_a) == []


def test_experiment_results_and_learnings_respect_brand(repo, brand_a, brand_b):
    eid = repo.create_experiment(brand_a, title="T", hypothesis="H", design_type="randomized_ab")
    stats = analyze_ab(100, 10, 100, 12).to_dict()
    with pytest.raises(ValueError):
        repo.save_experiment_result(brand_b, eid, "manual_entry", stats)
    with pytest.raises(ValueError):
        repo.add_learning(brand_b, "x", experiment_id=eid)
    rid = repo.save_experiment_result(brand_a, eid, "manual_entry", stats)
    assert repo.get_experiment_result(rid, brand_b) is None
    with pytest.raises(ValueError):
        repo.update_experiment_decision(rid, brand_b, "do_not_roll_out", "note")


def test_bundle_for_one_brand_never_reads_another(repo):
    demo_data.seed_demo_brands(repo)
    w = repo.brand_by_name("Harborlight Voyages (fictional)")
    demo_loader.load_travel_demo(repo, w["id"])
    other = repo.create_brand(name="Uploads only")
    b = compute_bundle(repo, other)
    assert b.facts() == {} and b.yoy is None and b.cohort_table is None


# ----------------------------------------------------------- SQLite persistence
def test_experiment_result_decision_persists_to_disk(tmp_path):
    path = tmp_path / "p.sqlite3"
    conn = connect(path)
    init_db(conn)
    r = Repository(conn)
    bid = r.create_brand(name="B")
    eid = r.create_experiment(bid, title="T", hypothesis="H", design_type="randomized_ab")
    with pytest.raises(ValueError, match="why"):
        r.save_experiment_result(bid, eid, "manual_entry", analyze_ab(100, 10, 100, 12).to_dict(), "roll_out", "")
    rid = r.save_experiment_result(bid, eid, "manual_entry", analyze_ab(1000, 100, 1000, 130).to_dict())
    r.update_experiment_decision(rid, bid, "continue_as_planned", "Interval is wide; run the planned 28 days.")
    lid = r.add_learning(bid, "Extend the test.", experiment_id=eid, experiment_result_id=rid)
    conn.close()
    r2 = Repository(connect(path))
    res = r2.get_experiment_result(rid, bid)
    assert res["decision"] == "continue_as_planned" and res["decided_at"] and res["stats"]["treatment_conversions"] == 130
    assert r2.list_learnings(bid)[0]["experiment_result_id"] == rid and r2.list_learnings(bid)[0]["id"] == lid


def test_briefing_persists_and_links_learnings(tmp_path):
    path = tmp_path / "b.sqlite3"
    conn = connect(path)
    init_db(conn)
    r = Repository(conn)
    bid = r.create_brand(name="B")
    brf = r.save_briefing(bid, {"q": "x"}, {"f.a": {"label": "A", "value": 1.0, "kind": "int", "display": "1"}},
                          {"key_observations": []}, {"rejected": []}, "demo")
    r.add_learning(bid, "Reviewed", briefing_id=brf)
    conn.close()
    r2 = Repository(connect(path))
    assert r2.get_briefing(brf, bid)["facts"]["f.a"]["display"] == "1"
    assert r2.list_learnings(bid)[0]["briefing_id"] == brf


OLD_SCHEMA = """
CREATE TABLE brands (id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT DEFAULT '', offering TEXT DEFAULT '',
  audience TEXT DEFAULT '', positioning TEXT DEFAULT '', voice TEXT DEFAULT '', objectives TEXT DEFAULT '',
  customer_problems TEXT DEFAULT '', channels TEXT DEFAULT '', constraints TEXT DEFAULT '', campaign_concept TEXT DEFAULT '',
  is_demo INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE learnings (id TEXT PRIMARY KEY, brand_id TEXT NOT NULL, analysis_id TEXT, experiment_id TEXT,
  campaign_id TEXT, text TEXT NOT NULL, status TEXT DEFAULT 'human_reviewed', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
INSERT INTO brands (id, name, is_demo) VALUES ('brd_old1', 'Old demo brand', 1), ('brd_old2', 'My shop', 0);
INSERT INTO learnings (id, brand_id, text) VALUES ('lrn_old', 'brd_old1', 'Keep this learning');
"""


def test_migration_of_a_v01_database_keeps_all_rows(tmp_path):
    path = tmp_path / "old.sqlite3"
    raw = sqlite3.connect(path)
    raw.executescript(OLD_SCHEMA)
    raw.commit()
    raw.close()
    conn = connect(path)
    init_db(conn)                      # creates new tables and applies column migrations
    r = Repository(conn)
    assert {b["id"]: b["measurement_profile"] for b in r.list_brands()} == {"brd_old1": "general", "brd_old2": "general"}
    assert r.list_learnings("brd_old1")[0]["text"] == "Keep this learning"
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
    assert migrate(conn) == []         # idempotent


# -------------------------------------------------------- AI briefing checks
FACTS = {"yoy.revenue.growth": {"label": "Revenue growth", "value": 0.05, "kind": "signed_pct", "display": "+5.00%"},
         "funnel.friction_1": {"label": "Friction", "value": None, "kind": "text", "display": "Start booking to Complete booking"}}


def test_briefing_validation_rejects_untraced_numbers_and_unknown_ids():
    b = AnalyticsBriefing.model_validate({
        "key_observations": [
            {"text": "Revenue grew {{yoy.revenue.growth}}.", "fact_ids": ["yoy.revenue.growth", "made.up"]},
            {"text": "Revenue grew 12% last year.", "fact_ids": ["yoy.revenue.growth"]},
            {"text": "Spend rose {{spend.invented}}.", "fact_ids": []},
            {"text": "Things look good overall.", "fact_ids": []},
        ],
        "potential_explanations": [{"text": "Prices may be unclear at {{funnel.friction_1}}.", "fact_ids": []}],
        "proposed_experiments": [{"hypothesis": "Show full price earlier lifts completion by 3.5%.", "primary_metric": "Completion"}],
        "limitations": ["Synthetic data.", "Only 2,000 rows were used."],
    })
    accepted, report = services.validate_briefing(b, FACTS)
    assert [i["text"] for i in accepted["key_observations"]] == ["Revenue grew {{yoy.revenue.growth}}."]
    assert accepted["key_observations"][0]["fact_ids"] == ["yoy.revenue.growth"]
    assert report["removed_unknown_fact_ids"] == ["made.up"]
    reasons = " ".join(r["reason"] for r in report["rejected"])
    assert "not tied to calculated data" in reasons and "unknown fact id" in reasons and "at least one verified fact" in reasons
    assert accepted["potential_explanations"][0]["text"].startswith("Hypothesis:")
    assert accepted["proposed_experiments"] == [] and accepted["limitations"] == ["Synthetic data."]


def test_offline_demo_briefing_is_fully_grounded(repo):
    demo_data.seed_demo_brands(repo)
    w = repo.brand_by_name("Harborlight Voyages (fictional)")
    demo_loader.load_travel_demo(repo, w["id"])
    b = compute_bundle(repo, w["id"])
    facts = b.facts()
    assert {"yoy.revenue.growth", "cohort.first_time.revenue_share", "funnel.overall_conversion",
            "offer.Early_Booking.conversion_rate", "model.test_mape"} <= set(facts)
    res = services.brief_analytics(AIClient(make_settings(demo_ai=True)), w, facts, b.data_labels, "question")
    assert res.source == "demo" and res.extra["validation"]["rejected"] == []
    assert res.data["key_observations"][0]["text"].startswith("Rule-based summary")
    assert all(f in facts for f in res.extra["validation"]["used_fact_ids"])


def test_model_briefing_with_invented_numbers_is_filtered(make_ai, repo):
    reply = {"key_observations": [{"text": "Conversion fell by 0.4 pp.", "fact_ids": []},
                                  {"text": "Revenue changed {{yoy.revenue.growth}}.", "fact_ids": ["yoy.revenue.growth"]}],
             "limitations": ["Observational."]}
    ai, transport = make_ai(reply)
    bid = repo.create_brand(name="B")
    res = services.brief_analytics(ai, repo.get_brand(bid), FACTS, ["synthetic"])
    assert len(res.data["key_observations"]) == 1 and len(res.extra["validation"]["rejected"]) == 1
    sent = transport.calls[0]["messages"][1]["content"]
    assert "yoy.revenue.growth" in sent and "+5.00%" in sent           # model sees fact ids and verified values only
    with pytest.raises(ValueError):
        services.brief_analytics(ai, repo.get_brand(bid), {}, [])


def test_full_offline_travel_workflow(repo):
    demo_data.seed_demo_brands(repo)
    out = demo_loader.run_offline_travel_workflow(repo, AIClient(make_settings(demo_ai=True)))
    bid = out["brand_id"]
    assert out["approved_insights"] >= 1 and out["rejected_statements"] == 0 and out["cohort_checks"]["no_double_counting"]
    assert len(out["experiment_results"]) == 3
    assert all(r["decision"] == "undecided" for r in repo.list_experiment_results(bid))    # decisions are left to a person
    assert repo.list_learnings(bid) == []                                                # nothing saved without review
    from src.mi.reporting import brand_report_markdown
    md = brand_report_markdown(repo, bid)
    assert "Experiment results and human decisions" in md and out["briefing_id"] in md
    assert "SYNTHETIC, FICTIONAL" not in md and "(fictional)" not in md.splitlines()[0]
