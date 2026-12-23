"""Optional live API smoke test. Skipped unless explicitly enabled AND a key is configured:

    MI_RUN_LIVE_TESTS=1 OPENAI_API_KEY=sk-... pytest tests/test_live_smoke.py -s

It makes one small real request (a few cents at most) and checks the real response validates.
"""

import pytest

from src.mi.ai import services
from src.mi.ai.client import AIClient
from src.mi.config import load_settings

settings = load_settings()
pytestmark = pytest.mark.skipif(
    not (settings.live_tests and settings.has_api_key),
    reason="Live test disabled. Set MI_RUN_LIVE_TESTS=1 and OPENAI_API_KEY to run.")


def test_live_research_synthesis_validates_against_schema():
    rows = [{"ref": f"R{i:03d}", "text": t} for i, t in enumerate([
        "I wanted a gift that felt personal for my sister.", "I was unsure how long a custom order takes.",
        "Handmade means someone spent time on it.", "Price was a worry before I knew the range."], start=1)]
    res = services.synthesize_research(AIClient(settings), {"name": "Smoke Brand", "positioning": "Personal gifts"}, rows)
    assert res.source == "openai" and res.data.insights
    valid = {r["ref"] for r in rows}
    assert all(set(i.evidence_refs) <= valid for i in res.data.insights)
