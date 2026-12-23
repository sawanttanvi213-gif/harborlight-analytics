"""Headless rendering tests for the v0.2 analytics UI (Streamlit AppTest; offline demo mode, no network)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
TRAVEL = "Harborlight Voyages (fictional)"


def errors(at):
    return [str(e.value)[:400] for e in at.exception]


def _repo():
    from src.mi.context import get_repo
    return get_repo()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("MI_DB_PATH", str(tmp_path / "ui2.sqlite3"))
    monkeypatch.setenv("MI_DEMO_AI", "1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    return at


def _open(at, page, brand_name=None):
    if brand_name:
        at.session_state["brand_id"] = _repo().brand_by_name(brand_name)["id"]
    at.session_state["nav"] = page
    at.run()
    assert not errors(at), errors(at)
    return at.session_state["brand_id"]


def _load_travel(at):
    bid = _open(at, "GrowthPilot AI", TRAVEL)
    at.button(key=f"travel_load_{bid}").click().run()
    assert not errors(at), errors(at)
    return bid


def test_travel_case_loads_and_every_growthpilot_tab_renders(app):
    bid = _load_travel(app)
    repo = _repo()
    assert {d["kind"] for d in repo.list_analytics_datasets(bid)} == {"journey", "cohort", "offer", "experiment", "clickstream"}
    assert len(repo.list_perf_datasets(bid)) == 1 and len(repo.list_experiments(bid)) == 3
    labels = {m.label for m in app.metric}
    for expected in ["Revenue growth", "Conversion rate change", "Revenue contribution", "Holdout error (MAPE)",
                     "Baseline: same week last year", "ROAS (ads only)"]:
        assert expected in labels, expected
    md = " ".join(m.value for m in app.markdown)
    assert "No double counting" in md
    warn = " ".join(w.value for w in app.warning)
    assert "only shown to returning customers" in warn                 # offer comparability warning
    info = " ".join(i.value for i in app.info)
    assert "Leap-year adjustment" in info                             # 2025 (365 days) vs 2024 (366 days)
    captions = " ".join(c.value for c in app.caption)
    assert "Synthetic, fictional data" not in captions                 # v0.5.0: no per-view data labels
    app.button(key=f"travel_load_{bid}").click().run()                 # idempotent
    assert len(_repo().list_analytics_datasets(bid)) == 5


def test_customer_journeys_page_renders_funnel_and_hypotheses(app):
    _load_travel(app)
    _open(app, "Customer Journeys")
    md = " ".join(m.value for m in app.markdown)
    assert "Potential friction points" in md and "Hypothesis" in md
    assert "Overall booking conversion" in {m.label for m in app.metric}
    app.radio(key=[r.key for r in app.radio if r.key and r.key.startswith("cj_seg_")][0]).set_value("channel").run()
    assert not errors(app), errors(app)


def test_experiment_results_calculate_and_save_human_decision(app):
    bid = _load_travel(app)
    _open(app, "Experiment Library")
    plan = next(o for o in app.selectbox(key="er_plan").options if "EXP-CABIN-COMPARE" in o)
    app.selectbox(key="er_plan").set_value(plan).run()
    exp = next(e for e in _repo().list_experiments(bid) if "EXP-CABIN-COMPARE" in e["title"])
    app.radio(key=f"er_src_{exp['id']}").set_value("Saved experiment dataset (this brand)").run()
    assert not errors(app), errors(app)
    assert {"Absolute lift", "p-value", "Relative lift"} <= {m.label for m in app.metric}
    md = " ".join(m.value for m in app.markdown)
    assert "No winner is declared automatically" in md
    [r for r in app.radio if r.label == "Decision"][0].set_value("continue_as_planned")
    [t for t in app.text_area if t.label.startswith("Why")][0].input("Interval includes zero; run longer.")
    [c for c in app.checkbox if c.label.startswith("Also save")][0].check()
    [b for b in app.button if b.label == "Save result and decision"][0].click().run()
    assert not errors(app), errors(app)
    saved = _repo().list_experiment_results(bid, exp["id"])
    assert len(saved) == 1 and saved[0]["decision"] == "continue_as_planned"
    assert saved[0]["source_label"] == "demo_synthetic"
    assert any(l["experiment_result_id"] == saved[0]["id"] for l in _repo().list_learnings(bid))


def test_manual_entry_with_zero_conversions_is_safe(app):
    bid = _open(app, "Experiment Library")
    eid = _repo().create_experiment(bid, title="Price display test", hypothesis="Showing the full price lifts bookings.",
                                    design_type="randomized_ab")
    app.run()
    plan = next(o for o in app.selectbox(key="er_plan").options if "Price display test" in o)
    app.selectbox(key="er_plan").set_value(plan).run()
    app.radio(key=f"er_src_{eid}").set_value("Enter numbers").run()
    app.number_input(key=f"er_n1_{eid}").set_value(40).run()
    app.number_input(key=f"er_c1_{eid}").set_value(0).run()
    app.number_input(key=f"er_n2_{eid}").set_value(38).run()
    app.number_input(key=f"er_c2_{eid}").set_value(2).run()
    assert not errors(app), errors(app)
    assert "Fisher" in " ".join(c.value for c in app.caption)
    assert any("Small sample" in w.value for w in app.warning)
    rel = next(m for m in app.metric if m.label == "Relative lift")
    assert rel.value == "n/a"
    [b for b in app.button if b.label == "Save result and decision"][0].click().run()      # undecided needs no note
    assert len(_repo().list_experiment_results(bid, eid)) == 1


def test_analytics_briefing_requires_review_before_saving(app):
    bid = _load_travel(app)
    app.radio(key=f"gp_amode_{bid}").set_value(
        "Analytics summary (YoY, customers, offers, funnel, experiments, model)").run()
    assert not errors(app), errors(app)
    app.button(key=f"gp_brief_{bid}").click().run()
    assert not errors(app), errors(app)
    md = " ".join(m.value for m in app.markdown)
    assert "Rule-based output" in md or "Rule-based summary" in " ".join(c.label for c in app.checkbox)
    app.button(key=f"brf_save_{bid}").click().run()                     # nothing ticked -> refused
    assert any("nothing is saved without human review" in e.value for e in app.error)
    assert _repo().list_briefings(bid) == []
    picks = [c for c in app.checkbox if c.key and c.key.startswith(f"brf_pick_{bid}_key_observations")]
    assert picks
    picks[0].check().run()
    app.button(key=f"brf_save_{bid}").click().run()
    assert not errors(app), errors(app)
    brf = _repo().list_briefings(bid)
    assert len(brf) == 1 and brf[0]["ai_source"] == "demo"
    learnings = _repo().list_learnings(bid)
    assert len(learnings) == 1 and learnings[0]["briefing_id"] == brf[0]["id"]
    assert "$" in learnings[0]["text"] or "%" in learnings[0]["text"]  # placeholders were resolved to verified values
    assert "{{" not in learnings[0]["text"]


def test_reports_page_lists_datasets_without_demo_labels(app):
    _load_travel(app)
    _open(app, "Reports")
    md = " ".join(m.value for m in app.markdown)
    assert "Analytics datasets" in md and "Contains synthetic, fictional data" not in md
