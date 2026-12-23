"""AppTest: Summary and actions (Executive Overview) and Forecast and budget (Decision Lab) with real calculations."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
TRAVEL = "Harborlight Voyages (fictional)"


@pytest.fixture(scope="module")
def demo_app(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    d = tmp_path_factory.mktemp("demo")
    mp.setenv("MI_DB_PATH", str(d / "main.sqlite3"))
    mp.setenv("MI_DEMO_AI", "1")
    mp.delenv("OPENAI_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=400)
    at.run()
    at.session_state["nav"] = "Executive Overview"
    at.run()
    yield at, d
    mp.undo()


def errors(at):
    return [str(e.value)[:400] for e in at.exception]


def test_single_database_with_only_the_fictional_brand(demo_app):
    at, d = demo_app
    assert not errors(at), errors(at)
    assert sorted(p.name for p in d.glob("*.sqlite3")) == ["main.sqlite3"]
    from src.mi.context import get_repo
    assert [b["name"] for b in get_repo().list_brands()] == [TRAVEL]
    md = " ".join(m.value for m in at.markdown)
    assert "Synthetic demonstration" not in md        # v0.5.0: no banner on every page
    assert "Tananyarns" not in md and "Tantasticc" not in md


def test_summary_answers_five_questions_with_levels(demo_app):
    at, _ = demo_app
    md = " ".join(m.value for m in at.markdown)
    for q in ["What happened?", "associated with the change?", "likely to happen next?", "What should we do?",
              "potential financial impact?"]:
        assert q in md, q
    for level in ["Descriptive", "Predictive", "Prescriptive"]:
        assert level in md
    labels = {m.label for m in at.metric}
    assert {"Revenue", "Bookings", "Conversion rate", "+1 pp booking completion"} <= labels


def test_recommendations_generate_on_the_summary_page(demo_app):
    at, _ = demo_app
    bid = at.session_state["brand_id"]
    at.button(key=f"rec_gen_{bid}").click().run()
    assert not errors(at), errors(at)
    md = " ".join(m.value for m in at.markdown)
    assert "Rule-based summary" in md and "Waiting for review" in md


def test_forecast_and_budget_tabs_render(demo_app):
    at, _ = demo_app
    at.session_state["nav"] = "Decision Lab"
    at.run()
    assert not errors(at), errors(at)
    labels = {m.label for m in at.metric}
    assert {"Incremental bookings", "Selected model", "Holdout error (WAPE)", "Modeled extra bookings / week"} <= labels
    for choice in ["Funnel opportunities", "Customers and offers", "Periods and drivers (YoY, MoM, WoW)"]:
        at.radio(key="dl_more").set_value(choice).run()
        assert not errors(at), (choice, errors(at))
        if choice == "Funnel opportunities":
            assert "Largest absolute loss" in {m.label for m in at.metric}
