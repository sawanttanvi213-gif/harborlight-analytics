"""Privacy and terms pages. Every statement here describes what the code actually does; keep them in sync."""

from __future__ import annotations

import streamlit as st

from ..context import AppContext
from ..ui.components import page_header


def leave_legal() -> None:
    """Clear ?page=Privacy|Terms so the sidebar page shows again."""
    st.query_params.clear()


def _back() -> None:
    st.button("Back to the app", on_click=leave_legal, key="legal_back")


def render_privacy(ctx: AppContext) -> None:
    page_header("Privacy", "What this app stores and where it goes.")
    st.markdown("""
**Stored here.** Brands, uploaded research and performance files, insights, campaigns, experiments, analyses,
learnings and a log of AI calls (task, model, token counts) are kept in this app's SQLite database.

**Sent to OpenAI**, only when an API key is set: cleaned research text (up to 150 rows), the brand profile,
briefs, concepts, verified KPI summaries and the notes you type. Raw performance rows are not sent. Rows that look
like instructions to the AI are left out. In rule-based mode (no API key) nothing is sent anywhere.

**Fonts** load from Google Fonts, which sees your IP address. Streamlit usage statistics are switched off.

**No sign in.** Anyone with this app's link can see its data, so do not upload names, emails or other personal
details.

**Deleting data.** There is no delete button yet. The person running this app can remove everything by deleting
the database file.
""")
    _back()


def render_terms(ctx: AppContext) -> None:
    page_header("Terms", "How to use this app.")
    st.markdown("""
**Provided as is**, as a working demo, with no warranty.

**AI output is a suggestion.** Review every insight, campaign and analysis before acting on it. Rule-based output
is labelled as such.

**Numbers describe, they do not prove.** KPIs are calculated from the files you upload. Revenue / spend and ROAS are
not profit, and observational comparisons do not show cause.

**Your data.** Only upload files you have the right to use, with personal details removed.
""")
    _back()


LEGAL_PAGES = {"Privacy": render_privacy, "Terms": render_terms}


def footer() -> None:
    st.markdown('<footer class="mi-footer"><a href="?page=Privacy" target="_self">Privacy</a>'
                '<a href="?page=Terms" target="_self">Terms</a></footer>', unsafe_allow_html=True)
