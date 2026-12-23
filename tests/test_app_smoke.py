"""Headless UI tests with Streamlit's AppTest (renders the real app; no browser, no network)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")

from src.mi import story

PAGES = story.PAGE_KEYS


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("MI_DB_PATH", str(tmp_path / "ui.sqlite3"))
    monkeypatch.setenv("MI_DEMO_AI", "1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    return at


def errors(at):
    return [str(e.value)[:300] for e in at.exception]


def test_every_page_renders_without_exceptions(app):
    assert not errors(app)
    for page in PAGES:
        app.session_state["nav"] = page
        app.run()
        assert not errors(app), (page, errors(app))


def test_only_the_fictional_brand_exists_and_its_data_is_loaded(app):
    from src.mi.context import get_repo
    repo = get_repo()
    assert [b["name"] for b in repo.list_brands()] == ["Harborlight Voyages (fictional)"]
    bid = app.session_state["brand_id"]
    assert repo.list_perf_datasets(bid) and len(repo.list_analytics_datasets(bid)) == 5
    keys = {w.key for w in app.selectbox}
    assert "brand_id" not in keys                       # no brand switcher
    md = " ".join(m.value for m in app.markdown)
    assert "Harborlight Voyages is a fictional cruise line" in md and "Synthetic demonstration" not in md and "Tananyarns" not in md and "Tantasticc" not in md


def test_overview_is_short_and_starts_the_walkthrough(app):
    md = " ".join(m.value for m in app.markdown)
    assert story.BUSINESS_QUESTION in md.replace("&#x27;", "'")
    assert [m.label for m in app.metric] == ["Revenue", "Bookings", "Booking conversion", "Average booking value"]
    assert all(label.split(". ", 1)[-1] in md for _, label, _, _ in story.STEPS[1:])
    app.button(key="ov_start").click().run()
    assert app.session_state["nav"] == story.PAGE_KEYS[1]


def test_back_and_next_follow_the_story_order(app):
    app.session_state["nav"] = story.PAGE_KEYS[1]
    app.run()
    for expected in story.PAGE_KEYS[2:]:
        app.button(key="nav_next").click().run()
        assert not errors(app), errors(app)
        assert app.session_state["nav"] == expected
    assert "nav_next" not in {b.key for b in app.button}
    app.button(key="nav_back").click().run()
    assert app.session_state["nav"] == story.PAGE_KEYS[-2]
    app.session_state["nav"] = story.PAGE_KEYS[-1]
    app.run()
    app.button(key="nav_restart").click().run()
    assert app.session_state["nav"] == "Overview"


def test_no_api_key_and_no_demo_mode_shows_actionable_notice(tmp_path, monkeypatch):
    monkeypatch.setenv("MI_DB_PATH", str(tmp_path / "nokey.sqlite3"))
    monkeypatch.setenv("MI_DEMO_AI", "0")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=300)
    at.run()
    at.session_state["nav"] = "ConsumerMind AI"
    at.run()
    assert not errors(at)
    bid = at.session_state["brand_id"]
    at.button(key=f"rs_demo_{bid}").click().run()      # uploads and review still work without AI
    assert not errors(at)
    assert any("OPENAI_API_KEY" in w.value for w in at.warning)
    assert at.button(key=f"cm_run_{bid}").disabled


def test_research_to_approval_flow_through_the_ui(app):
    app.session_state["nav"] = "ConsumerMind AI"
    app.run()
    bid = app.session_state["brand_id"]
    app.button(key=f"rs_demo_{bid}").click().run()
    assert not errors(app)
    app.button(key=f"cm_run_{bid}").click().run()
    assert not errors(app), errors(app)
    approve = [b for b in app.button if b.key and b.key.startswith("ap_")]
    assert approve, "expected proposed insights with Approve buttons"
    approve[0].click().run()
    assert not errors(app)
    from src.mi.context import get_repo
    assert len(get_repo().list_insights(bid, status="approved")) == 1


def test_growthpilot_dashboard_uses_the_preloaded_data(app):
    app.session_state["nav"] = "GrowthPilot AI"
    app.run()
    assert not errors(app), errors(app)
    bid = app.session_state["brand_id"]
    from src.mi.context import get_repo
    saved = get_repo().list_perf_datasets(bid)
    assert len(saved) == 1 and saved[0]["source_label"] == "demo_synthetic"
    labels = [m.label for m in app.metric]
    assert "Revenue" in labels and "ROAS (ads only)" in labels
    app.button(key=f"gp_gen_{bid}").click().run()
    assert not errors(app), errors(app)
    assert any("Rule-based summary" in m.value for m in app.markdown)
    app.button(key="gp_save_analysis").click().run()
    assert len(get_repo().list_analyses(bid)) == 1


def test_flawed_sample_shows_validation_warnings_in_ui(app):
    app.session_state["nav"] = "GrowthPilot AI"
    app.run()
    bid = app.session_state["brand_id"]
    app.radio(key=f"gp_mode_{bid}").set_value("Flawed sample (shows validation)").run()
    assert not errors(app)
    text = " ".join(w.value for w in app.warning)
    assert "negative 'spend'" in text and "duplicate" in text and "Inconsistent channel names" in text


@pytest.mark.parametrize("page,heading", [("Privacy", "# Privacy"), ("Terms", "# Terms")])
def test_legal_pages_render_and_return(tmp_path, monkeypatch, page, heading):
    monkeypatch.setenv("MI_DB_PATH", str(tmp_path / "legal.sqlite3"))
    monkeypatch.setenv("MI_DEMO_AI", "1")
    at = AppTest.from_file(APP, default_timeout=300)
    at.query_params["page"] = page
    at.run()
    assert not errors(at), errors(at)
    assert any(m.value.strip() == heading for m in at.markdown)
    at.button(key="legal_back").click().run()
    assert not errors(at), errors(at)
    assert not any(m.value.strip() == heading for m in at.markdown)


def test_footer_links_on_every_page(app):
    for page in PAGES:
        app.session_state["nav"] = page
        app.run()
        html = " ".join(m.value for m in app.markdown)
        assert 'href="?page=Privacy"' in html and 'href="?page=Terms"' in html, page


def test_loading_skeleton_is_cleared_after_generation(app):
    app.session_state["nav"] = "GrowthPilot AI"
    app.run()
    bid = app.session_state["brand_id"]
    app.button(key=f"gp_gen_{bid}").click().run()
    assert not errors(app), errors(app)
    html = " ".join(m.value for m in app.markdown)
    assert "Rule-based summary" in html
    assert 'class="mi-skel"' not in html
