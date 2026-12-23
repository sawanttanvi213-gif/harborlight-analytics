from __future__ import annotations

import streamlit as st

from ..context import AppContext
from ..reporting import brand_report_markdown, public_name
from ..ui.components import empty_state, md_safe, page_header, takeaway


def render(ctx: AppContext) -> None:
    page_header('Report', 'What did we find and decide, in one traceable record?')
    if ctx.brand is None:
        empty_state("Data is loading", "Reload the page in a moment.")
        return
    repo, bid = ctx.repo, ctx.brand["id"]
    md = brand_report_markdown(repo, bid)
    approved = len(repo.list_insights(bid, status="approved"))
    decisions = len(repo.list_experiment_results(bid))
    reviewed = sum(1 for r in repo.list_recommendations(bid) if r["status"] != "pending_review")
    takeaway("Everything you approved, decided and reviewed, with the numbers behind it. Download it to share.")
    cols = st.columns(3)
    cols[0].metric("Approved insights", f"{approved:,}")
    cols[1].metric("Experiment decisions", f"{decisions:,}")
    cols[2].metric("Reviewed recommendations", f"{reviewed:,}")
    st.download_button("Download brand report (Markdown)", md, file_name=f"{public_name(ctx.brand['name'])}_intelligence_report.md",
                       mime="text/markdown", key="dl_brand_report", type="primary")
    with st.expander("Read the full report here"):
        st.markdown(md_safe(md))  # escape $ so amounts are not rendered as LaTeX; the download keeps plain text
