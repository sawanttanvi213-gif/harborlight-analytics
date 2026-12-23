"""v0.3.1: session clickstream (paths, dwell, exits), channel CAC, budget scenario comparison, Harborlight rename."""

from datetime import date

import pandas as pd
import pytest

from src.mi import demo_data, demo_loader, travel_clickstream, travel_data, travel_mmm
from src.mi.analytics import clickstream as cs
from src.mi.analytics import cohorts, mmm, optimizer, yoy
from src.mi.analytics.validation import validate_performance_csv
from src.mi.db import SCHEMA_VERSION, connect, init_db
from src.mi.repositories import Repository

HEADER = "session_id,date,channel,customer_type,page,event_index,dwell_seconds\n"


@pytest.fixture(scope="module")
def clicks():
    df, rep = cs.validate_clickstream(travel_clickstream.generate().to_csv(index=False))
    assert rep.is_usable and not rep.warnings
    return df


def test_clickstream_generation_is_reproducible():
    a, b = travel_clickstream.generate(n=200), travel_clickstream.generate(n=200)
    pd.testing.assert_frame_equal(a, b)
    assert set(a["data_label"]) == {"synthetic_fictional"}


def test_summary_counts_reconcile(clicks):
    s = cs.summary(clicks)
    assert s["sessions"] == clicks["session_id"].nunique() == s["completed"] + s["abandoned"]
    pt = cs.page_table(clicks)
    # Every abandoned session exits exactly once; completed sessions do not exit.
    assert pt["exits"].sum() == s["abandoned"]
    assert pt.loc[pt["page"] == "complete_booking", "exits"].iloc[0] == 0
    assert pt["views"].sum() == len(clicks)


def test_session_completion_close_to_funnel_rate(clicks):
    # The sample is generated independently, but it should sit in the same range as the weekly funnel (about 2.5%).
    assert 0.015 < cs.summary(clicks)["completion_rate"] < 0.045


def test_transitions_and_paths(clicks):
    t = cs.transitions(clicks)
    assert t["transitions"].sum() == len(clicks) - clicks["session_id"].nunique()
    assert {"forward", "back"} <= set(t["direction"])
    p = cs.top_paths(clicks, 50)
    assert p["share_of_sessions"].sum() <= 1.0 + 1e-9
    assert p["completion_rate"].between(0, 1).all()


def test_dwell_by_outcome_is_descriptive(clicks):
    d = cs.dwell_by_outcome(clicks)
    assert list(d["page"])[0] == "landing_page"
    assert "not why" in cs.CAUSAL_NOTE


def test_validation_excludes_whole_bad_sessions():
    text = HEADER + "\n".join([
        "A,2025-01-01,Email,returning,landing_page,1,10",
        "A,2025-01-01,Email,returning,browse_itineraries,2,20",
        "B,2025-01-01,Email,returning,landing_page,1,10",      # gap: 1 then 3
        "B,2025-01-01,Email,returning,compare_cabins,3,10",
        "C,2025-01-01,Email,returning,complete_booking,1,5",    # completion not last
        "C,2025-01-01,Email,returning,landing_page,2,5",
        "D,2025-01-01,Email,returning,checkout_page,1,5",       # unknown page
        "E,2025-01-01,Email,returning,landing_page,1,-3",       # negative dwell
    ])
    df, rep = cs.validate_clickstream(text)
    assert set(df["session_id"]) == {"A"}
    assert rep.rows_used == 2 and rep.rows_excluded == 6 and len(rep.warnings) == 4


def test_validation_blocks_missing_columns():
    df, rep = cs.validate_clickstream("session_id,page\nA,landing_page\n")
    assert df is None and "dwell_seconds" in rep.errors[0]


def test_channel_cac_reconciles_with_blended():
    text = (travel_data.DATA_DIR / travel_data.TRAVEL_CAMPAIGN).read_text(encoding="utf-8")
    camp = yoy.from_performance(validate_performance_csv(text)[0])
    w = (date(2025, 1, 1), date(2025, 12, 31))
    t = cohorts.acquisition_cost_by(camp, *w)
    b = cohorts.acquisition_cost(camp, *w)
    assert t["new_customers"].sum() == b["new_customers"] and abs(t["spend"].sum() - b["spend"]) < 0.01
    paid = t[t["spend"] > 0]
    assert ((paid["cac"] - paid["spend"] / paid["new_customers"]).abs() < 1e-9).all()
    assert t.loc[t["spend"] == 0, "cac"].isna().all()   # owned channels have no CAC


@pytest.fixture(scope="module")
def mres():
    data, truth = travel_mmm.generate()
    p = {c: (v["theta"], v["K"], v["s"]) for c, v in travel_mmm.TRUE_PARAMS.items()}
    return mmm.run_mmm(data, truth=truth, bootstrap_reps=10, fixed_params=p)


def test_budget_scenarios_compare_and_flag_extrapolation(mres):
    cur = {c: mres.current_spend(c) for c in mres.channels}
    big = {c: mres.observed_range(c)[1] * 2 for c in mres.channels}
    out = optimizer.compare_scenarios(mres, {"Current": cur, "Doubled max": big}, margin=0.3)
    assert out.loc[0, "bookings_vs_first"] == 0
    assert out.loc[0, "beyond_observed_spend"] == "none"
    assert out.loc[1, "beyond_observed_spend"] != "none"
    assert out.loc[1, "modeled_media_bookings"] > out.loc[0, "modeled_media_bookings"]   # curves are increasing
    # Saturation: doubling past the max costs more per modeled booking.
    assert out.loc[1, "cost_per_modeled_booking"] > out.loc[0, "cost_per_modeled_booking"]


def test_travel_brand_renamed_and_demo_loads_clickstream():
    conn = connect(":memory:")
    init_db(conn)
    repo = Repository(conn)
    demo_data.seed_demo_brands(repo)
    assert repo.brand_by_name("Wavecrest Voyages (fictional)") is None
    b = repo.brand_by_name("Harborlight Voyages (fictional)")
    demo_loader.load_travel_demo(repo, b["id"])
    assert len(repo.list_analytics_datasets(b["id"], "clickstream")) == 1
    other = repo.create_brand(name="Uploads only")
    assert repo.list_analytics_datasets(other, "clickstream") == []


def test_existing_database_brand_is_renamed_by_migration(tmp_path):
    path = str(tmp_path / "old.sqlite3")
    conn = connect(path)
    init_db(conn)
    r = Repository(conn)
    bid = r.create_brand(name="Wavecrest Voyages (fictional)", is_demo=True, measurement_profile="travel")
    mine = r.create_brand(name="Wavecrest Voyages (fictional) copy")
    conn.close()
    conn2 = connect(path)
    init_db(conn2)
    r2 = Repository(conn2)
    assert r2.get_brand(bid)["name"] == "Harborlight Voyages (fictional)"
    assert r2.get_brand(mine)["name"] == "Wavecrest Voyages (fictional) copy"   # user brands untouched
    assert conn2.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
