"""Start here: the business question, four headline numbers and the walkthrough. Nothing else."""

from __future__ import annotations

import streamlit as st

from .. import story
from ..analytics.bundle import compute_bundle
from ..context import AppContext, go
from ..ui.components import empty_state, esc, guided, loading_skeleton
from . import decision_common as dc


@st.cache_resource(show_spinner=False, max_entries=4)
def _headline(_repo, brand_id: str, data_stamp: tuple):
    """Year over year headline numbers only (no models), so this page opens in a few seconds."""
    return compute_bundle(_repo, brand_id, include_model=False)


def _start_tour() -> None:
    st.session_state["guided"] = True
    go(story.PAGE_KEYS[1])


def render(ctx: AppContext) -> None:
    if guided():
        st.markdown('<div class="mi-hero-copy"><h1><span>Harborlight Voyages<br>booking analytics</span></h1>'
                    '<p>Eight short steps from customer research to a reviewed recommendation.</p></div>',
                    unsafe_allow_html=True)
        st.button("Start the walkthrough", type="primary", on_click=go, args=(story.PAGE_KEYS[1],), key="ov_start")
    else:
        st.markdown('<div class="mi-hero-copy"><h1><span>Harborlight Voyages<br>booking analytics</span></h1>'
                    '<p>Channels, offers, the booking funnel, experiments and forecasts, in one workspace.</p></div>',
                    unsafe_allow_html=True)
        row = st.container(horizontal=True)
        row.button("Open channel performance", type="primary", on_click=go, args=("GrowthPilot AI",), key="ov_open")
        row.button("Take the guided tour", on_click=_start_tour, key="ov_start")
    if ctx.brand is None:
        empty_state("Data is loading", "Reload the page in a moment.")
        return

    st.markdown("### The question")
    st.markdown(f'<div class="mi-question">{esc(story.BUSINESS_QUESTION)}</div>', unsafe_allow_html=True)

    bid = ctx.brand["id"]
    with loading_skeleton("Calculating the headline numbers", blocks=1):
        b = _headline(ctx.repo, bid, dc.stamp(ctx.repo, bid))
    y = b.yoy
    if y is not None:
        st.markdown(f"### {b.window[0]:%Y} compared with a year earlier")
        cur, ch = y.current, y.changes
        cols = st.columns(4)
        cols[0].metric("Revenue", dc.money_short(cur.get("revenue")),
                       None if ch.get("revenue") is None else f"{ch['revenue']:+.1%} YoY")
        cols[1].metric("Bookings", f"{cur.get('conversions', 0):,.0f}",
                       None if ch.get("conversions") is None else f"{ch['conversions']:+.1%} YoY")
        cols[2].metric("Booking conversion", f"{(cur.get('conversion_rate') or 0):.2%}",
                       None if ch.get("conversion_rate") is None else f"{ch['conversion_rate']:+.2f} pp YoY",
                       help="Bookings / visitors. The change is in percentage points.")
        cols[3].metric("Average booking value", dc.money(cur.get("avg_booking_value")),
                       None if ch.get("avg_booking_value") is None else f"{ch['avg_booking_value']:+.1%} YoY")
        st.caption(f"Observed, {b.window[0]:%b %Y} to {b.window[1]:%b %Y}, from the campaign file.")

    with st.expander("The eight steps"):
        rows = "".join(f'<li><b>{esc(label.split(". ", 1)[-1])}</b> <span>{esc(q)}</span></li>'
                       for _, label, q, _ in story.STEPS[1:])
        st.markdown(f'<ol class="mi-steps">{rows}</ol>', unsafe_allow_html=True)

    with st.expander("About this project"):
        st.markdown(
            "- **Data:** Harborlight Voyages is a fictional cruise line; its data is simulated by code in this project.\n"
            "- **Numbers:** calculated in Python and labelled observed, modeled or projected. AI text may only cite "
            "these numbers, never invent them.\n"
            "- **Causation:** channel and offer comparisons are associations. Only randomized tests support causal claims.\n"
            "- **AI:** without an API key the app runs in rule-based mode, and its output is labelled as not AI.\n"
            "- **Decisions:** a person reviews every recommendation and experiment decision, and the review is saved.")
