"""Harborlight Voyages booking analytics: a guided walkthrough from customer research to a reviewed recommendation.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st  # noqa: E402

from src.mi import story  # noqa: E402
from src.mi.context import build_context, go  # noqa: E402
from src.mi.pages import (campaigncraft, consumermind, decision_lab, executive, growthpilot,  # noqa: E402
                          journeys, library, overview, reports)
from src.mi.pages.legal import LEGAL_PAGES, footer, leave_legal  # noqa: E402
from src.mi.travel_data import TRAVEL_BRAND  # noqa: E402
from src.mi.ui.components import guided, install_workspace_defaults, mode_banner  # noqa: E402
from src.mi.ui.theme import CSS  # noqa: E402

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Harborlight Voyages analytics", page_icon=str(ROOT / "assets" / "favicon.png"),
                   layout="wide", initial_sidebar_state="auto")
st.markdown(CSS, unsafe_allow_html=True)
install_workspace_defaults()

MODULES = {
    "Overview": overview,
    "ConsumerMind AI": consumermind,
    "CampaignCraft AI": campaigncraft,
    "GrowthPilot AI": growthpilot,
    "Customer Journeys": journeys,
    "Experiment Library": library,
    "Decision Lab": decision_lab,
    "Executive Overview": executive,
    "Reports": reports,
}
# Sidebar order is the walkthrough order.
PAGES = {key: MODULES[key] for key in story.PAGE_KEYS}

st.session_state.setdefault("nav", "Overview")
# Deep link: ?page=Customer%20Journeys (used for documentation screenshots and bookmarks).
_requested = st.query_params.get("page")
if _requested in PAGES and not st.session_state.get("_deep_linked"):
    st.session_state["nav"] = _requested
    st.session_state["_deep_linked"] = True

boot = build_context(None)
brand = boot.repo.brand_by_name(TRAVEL_BRAND["name"])
st.session_state["brand_id"] = brand["id"] if brand else None

def _picked(widget_key: str) -> None:
    """A sidebar radio changed: its value becomes the page. "nav" stays plain state, never a widget key."""
    value = st.session_state.get(widget_key)
    if value:
        st.session_state["nav"] = value
    leave_legal()


def _nav_radio(widget_key: str, label: str, options: list[str], labels: dict) -> None:
    # Sync from "nav" before the widget exists, so Back, Next, deep links and buttons all move the selection.
    st.session_state[widget_key] = st.session_state["nav"] if st.session_state["nav"] in options else None
    st.radio(label, options, key=widget_key, index=None, format_func=labels.get, label_visibility="collapsed",
             on_change=_picked, args=(widget_key,))


with st.sidebar:
    st.markdown('<div class="mi-brandmark">Harborlight Voyages<small>Booking analytics</small></div>',
                unsafe_allow_html=True)
    st.toggle("Guided tour", key="guided",
              help="Shows the eight steps in story order with Back and Next. Off: the analyst workspace, "
                   "grouped by task, with details open.")
    if guided():
        _nav_radio("nav_tour", "Walkthrough", list(PAGES), story.LABELS)
    else:
        for group, keys in story.GROUPS:
            if group != "Home":
                st.markdown(f'<p class="mi-navgroup">{group}</p>', unsafe_allow_html=True)
            _nav_radio(f"nav_{group.lower()}", group, keys, story.WORKSPACE_LABELS)
    ctx = build_context(st.session_state.get("brand_id"))
    st.caption(f"AI status: {mode_banner(ctx.ai)}")
    if ctx.ai.mode == "openai" and ctx.settings.has_api_key:
        t = ctx.repo.token_totals()
        st.caption(f"Tokens used (all time): {t['prompt_tokens'] + t['completion_tokens']:,} in {t['calls']} call(s). "
                   f"Output capped at {ctx.settings.max_output_tokens:,} tokens per request.")

st.markdown('<a class="mi-skip" href="#main-content">Skip to content</a>', unsafe_allow_html=True)


def _back_next(page: str) -> None:
    prev_page, next_page = story.neighbours(page)
    st.divider()
    c1, c2 = st.columns(2)
    if prev_page:
        c1.button(f"Back: {(story.LABELS if guided() else story.WORKSPACE_LABELS)[prev_page]}", on_click=go,
                  args=(prev_page,), key="nav_back")
    labels = story.LABELS if guided() else story.WORKSPACE_LABELS
    if next_page:
        c2.button(f"Next: {labels[next_page]}", type="primary" if guided() else "secondary", on_click=go,
                  args=(next_page,), key="nav_next")
    else:
        c2.button("Back to the start", on_click=go, args=("Overview",), key="nav_restart")


def _scroll_to_top_on_page_change(page: str) -> None:
    """Streamlit keeps the scroll position between reruns, so a new page would open where the last one ended."""
    if st.session_state.get("_shown_page") == page:
        return
    first_load = "_shown_page" not in st.session_state
    st.session_state["_shown_page"] = page
    if first_load:
        return
    import streamlit.components.v1 as components
    components.html(
        "<script>/*%s*/const d=window.parent.document;"
        "const toTop=()=>{for(const s of ['[data-testid=\"stMain\"]','[data-testid=\"stAppViewContainer\"]']){"
        "const el=d.querySelector(s); if(el){el.scrollTop=0;}}};"
        "toTop(); for(const t of [100,300,600,1000,1600]){setTimeout(toTop,t);}</script>" % page,
        height=0)


legal_page = st.query_params.get("page")
if legal_page in LEGAL_PAGES:
    LEGAL_PAGES[legal_page](ctx)
else:
    page = st.session_state["nav"]
    _scroll_to_top_on_page_change(page)
    st.markdown('<div id="main-content" tabindex="-1"></div>', unsafe_allow_html=True)
    PAGES[page].render(ctx)
    if page != "Overview":
        _back_next(page)
footer()
