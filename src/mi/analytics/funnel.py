"""Booking-funnel calculations. Deterministic; no AI.

Cohort assumptions (also shown in the UI):
- Closed funnel: a visitor counted at a stage is also counted at every earlier stage. Rows that break this were
  excluded at validation.
- Counts are visit-level weekly totals of daily unique visitors. A person who visits on two days counts twice, and
  journeys that span two weeks are not linked across weeks.
- Stage-to-stage conversion = stage / previous stage. Drop-off = previous stage - stage.
- Friction points are the transitions with the largest observed drop-off. Why people drop off is NOT observed in
  these counts; any explanation is a hypothesis until research or an experiment supports it.
"""

from __future__ import annotations

import pandas as pd

from .datasets import JOURNEY_STAGES
from .kpis import safe_div

STAGE_LABELS = {
    "landing_page": "Landing page", "browse_itineraries": "Browse itineraries", "compare_cabins": "Compare cabins",
    "review_offer": "Review offer", "start_booking": "Start booking", "complete_booking": "Complete booking",
}

# Candidate explanations per transition. Always presented as hypotheses with the evidence that would test them.
HYPOTHESES = {
    "browse_itineraries": ("Landing pages may not match the ad or email promise, so visitors leave before browsing.",
                           "Compare landing-page bounce by campaign; run a message-match A/B test."),
    "compare_cabins": ("Itinerary pages may not make it clear how to see cabin options and prices.",
                       "Session recordings or click maps on itinerary pages; usability test with five first-time cruisers."),
    "review_offer": ("Cabin choices may be hard to compare side by side (size, view, price), so visitors stall.",
                     "Exit survey on the cabin step; A/B test a comparison table (see EXP-CABIN-COMPARE if loaded)."),
    "start_booking": ("Offer terms (deposit, cancellation, what is included) may be unclear at the review step.",
                      "Track clicks on terms links; interview visitors who reviewed an offer but did not start."),
    "complete_booking": ("The booking form may be long, or the final price may rise after taxes and fees.",
                         "Form-field drop-off analytics; compare quoted versus final price; test showing full price earlier."),
}


def stage_totals(df: pd.DataFrame) -> dict[str, int]:
    return {s: int(df[s].sum()) if len(df) else 0 for s in JOURNEY_STAGES}


def validate_counts(totals: dict[str, int]) -> list[str]:
    """Problems with aggregated stage counts (empty list = consistent)."""
    problems = []
    for s, v in totals.items():
        if v < 0:
            problems.append(f"{STAGE_LABELS[s]} has a negative count.")
    for a, b in zip(JOURNEY_STAGES, JOURNEY_STAGES[1:]):
        if totals[b] > totals[a]:
            problems.append(f"{STAGE_LABELS[b]} ({totals[b]:,}) exceeds {STAGE_LABELS[a]} ({totals[a]:,}).")
    return problems


def funnel_table(df: pd.DataFrame) -> pd.DataFrame:
    totals = stage_totals(df)
    landing = totals[JOURNEY_STAGES[0]]
    rows = []
    prev = None
    for i, s in enumerate(JOURNEY_STAGES):
        v = totals[s]
        rows.append({
            "step": i + 1, "stage": STAGE_LABELS[s], "stage_key": s, "visitors": v,
            "step_conversion": None if prev is None else safe_div(v, prev),
            "drop_off": None if prev is None else prev - v,
            "drop_off_pct": None if prev is None else (None if not prev else (prev - v) / prev),
            "share_of_landing": safe_div(v, landing),
        })
        prev = v
    return pd.DataFrame(rows)


def overall_conversion(df: pd.DataFrame) -> float | None:
    t = stage_totals(df)
    return safe_div(t["complete_booking"], t["landing_page"])


def friction_points(table: pd.DataFrame, top: int = 2, min_entrants: int = 100) -> list[dict]:
    """Transitions ranked by drop-off %, skipping steps with too few entrants to read reliably."""
    cand = []
    for i in range(1, len(table)):
        row, prev = table.iloc[i], table.iloc[i - 1]
        if prev["visitors"] < min_entrants or row["drop_off_pct"] is None or pd.isna(row["drop_off_pct"]):
            continue
        hyp, test = HYPOTHESES[row["stage_key"]]
        cand.append({"from": prev["stage"], "to": row["stage"], "to_key": row["stage_key"],
                     "drop_off": int(row["drop_off"]), "drop_off_pct": float(row["drop_off_pct"]),
                     "entrants": int(prev["visitors"]), "hypothesis": hyp, "how_to_test": test,
                     "evidence_status": "Hypothesis: the counts show where visitors leave, not why."})
    return sorted(cand, key=lambda c: c["drop_off_pct"], reverse=True)[:top]


def step_conversion_by(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Stage-to-stage conversion for each value of a dimension (for segment comparison)."""
    rows = []
    for value, g in df.groupby(column):
        t = funnel_table(g)
        r = {column: value, "landing_page": int(t.iloc[0]["visitors"]), "overall_conversion": overall_conversion(g)}
        for _, row in t.iloc[1:].iterrows():
            r[f"to_{row['stage_key']}"] = row["step_conversion"]
        rows.append(r)
    return pd.DataFrame(rows)


def largest_losses(table: pd.DataFrame) -> dict:
    """The step losing the most people (absolute) and the step with the highest abandonment rate (relative).

    These are often different steps: an early step with a modest rate can lose more people than a late step with a
    high rate, because more people pass through it.
    """
    t = table.iloc[1:].dropna(subset=["drop_off_pct"])
    if t.empty:
        return {}
    a = t.loc[t["drop_off"].astype(float).idxmax()]
    r = t.loc[t["drop_off_pct"].astype(float).idxmax()]
    prev = table["stage"].shift(1)
    return {"absolute_step": f"{prev[a.name]} to {a['stage']}", "absolute_loss": float(a["drop_off"]),
            "absolute_rate": float(a["drop_off_pct"]),
            "relative_step": f"{prev[r.name]} to {r['stage']}", "relative_rate": float(r["drop_off_pct"]),
            "relative_loss": float(r["drop_off"]), "same_step": a.name == r.name}
