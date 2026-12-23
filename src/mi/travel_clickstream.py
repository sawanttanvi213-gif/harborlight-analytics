"""Synthetic, fictional session-level clickstream for the Harborlight Voyages case (one row per page view).

Separate from the weekly funnel file: a sample of 2025 sessions with page order, back-navigation and recorded time on
page (dwell). Used for path, dwell and exit analysis in Customer Journeys. Reproducible from TRAVEL_CLICK_SEED.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .analytics.datasets import JOURNEY_STAGES

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CLICK_FILE = "travel_clickstream_synthetic.csv"
TRAVEL_CLICK_SEED = 20250101
N_SESSIONS = 4000

SEGMENTS = [  # channel, campaign_id, share of sessions
    ("Paid Search", "PS-GENERIC", 0.22), ("Paid Search", "PS-BRAND", 0.12), ("Paid Social", "SOC-PROSPECT", 0.18),
    ("Email", "EM-LOYALTY", 0.12), ("Organic Search", "ORG-SEO", 0.20), ("Affiliate", "AFF-PARTNERS", 0.10),
    ("Display", "DSP-RETARGET", 0.06),
]
OFFERS = ["No Offer", "Early Booking", "Family Package", "Loyalty Offer"]
# Probability of moving forward from each stage (index = current stage), by customer type.
FORWARD = {"first_time": [0.60, 0.45, 0.45, 0.42, 0.28], "returning": [0.72, 0.58, 0.58, 0.55, 0.45]}
BACK_FROM_COMPARE = 0.18         # chance of going back to itineraries after comparing cabins
MEDIAN_DWELL = {"landing_page": 25, "browse_itineraries": 70, "compare_cabins": 95, "review_offer": 60,
                "start_booking": 150, "complete_booking": 20}


def generate(seed: int = TRAVEL_CLICK_SEED, n: int = N_SESSIONS) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    seg_p = np.array([s[2] for s in SEGMENTS])
    seg_p = seg_p / seg_p.sum()
    rows = []
    start = date(2025, 1, 1)
    for i in range(1, n + 1):
        ch, camp, _ = SEGMENTS[rng.choice(len(SEGMENTS), p=seg_p)]
        returning = rng.random() < (0.55 if ch == "Email" else 0.25)
        ctype = "returning" if returning else "first_time"
        offers = OFFERS if returning else OFFERS[:3]
        offer = offers[rng.choice(len(offers))]
        day = start + timedelta(days=int(rng.integers(0, 365)))
        path = [0]
        stage = 0
        went_back = False
        while stage < 5:
            p = FORWARD[ctype][stage] + (0.04 if offer != "No Offer" and stage == 3 else 0.0)
            if stage == 2 and not went_back and rng.random() < BACK_FROM_COMPARE:
                path.append(1)       # back to itineraries, then usually forward again
                path.append(2)
                went_back = True
                continue
            if rng.random() >= p:
                break
            stage += 1
            path.append(stage)
        for k, s in enumerate(path, start=1):
            name = JOURNEY_STAGES[s]
            # Time on page is lognormal around a stage median; completed sessions spend a little longer on review.
            dwell = rng.lognormal(np.log(MEDIAN_DWELL[name]), 0.55)
            rows.append({"session_id": f"S{i:05d}", "date": day.isoformat(), "channel": ch, "campaign_id": camp,
                         "customer_type": ctype, "offer_type": offer, "page": name, "event_index": k,
                         "dwell_seconds": int(round(dwell)), "data_label": "synthetic_fictional"})
    return pd.DataFrame(rows)


def write_click_file(directory: Path | str = DATA_DIR) -> Path:
    path = Path(directory) / CLICK_FILE
    generate().to_csv(path, index=False)
    return path


if __name__ == "__main__":  # python -m src.mi.travel_clickstream
    print("wrote", write_click_file())
