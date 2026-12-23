"""Independent check of dashboard numbers.

Recomputes headline numbers straight from the raw CSV files with plain pandas (none of the app's analytics code),
then compares them with the facts the app shows (Executive Overview, Decision Lab, reports and AI all read the
same fact table). Exit code 1 if anything disagrees.

    .\\.venv\\Scripts\\python.exe scripts\\verify_numbers.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data"


def independent() -> dict[str, float]:
    c = pd.read_csv(DATA / "travel_campaign_performance_synthetic.csv", parse_dates=["date"])
    j = pd.read_csv(DATA / "travel_booking_journey_synthetic.csv", parse_dates=["week_start"])
    k = pd.read_csv(DATA / "travel_customer_cohorts_synthetic.csv", parse_dates=["booking_date"])
    cur = c[c["date"].dt.year == 2025]
    pri = c[c["date"].dt.year == 2024]
    jw = j[j["week_start"].dt.year == 2025]
    stages = ["landing_page", "browse_itineraries", "compare_cabins", "review_offer", "start_booking", "complete_booking"]
    tot = jw[stages].sum()
    losses = {f"{a}>{b}": tot[a] - tot[b] for a, b in zip(stages, stages[1:])}
    rates = {f"{a}>{b}": 1 - tot[b] / tot[a] for a, b in zip(stages, stages[1:])}
    n = k[k["booking_date"].dt.year == 2025].groupby("customer_id").size()
    abv = cur["revenue"].sum() / cur["bookings"].sum()
    return {
        "yoy.revenue.current": cur["revenue"].sum(),
        "yoy.revenue.prior": pri["revenue"].sum(),
        "yoy.bookings.current": cur["bookings"].sum(),
        "yoy.conversion_rate.current": cur["bookings"].sum() / cur["visitors"].sum(),
        "yoy.conversion_rate.change_pp": (cur["bookings"].sum() / cur["visitors"].sum()
                                          - pri["bookings"].sum() / pri["visitors"].sum()) * 100,
        "yoy.avg_booking_value.current": abv,
        "funnel.largest_absolute_loss": max(losses.values()),
        "funnel.largest_relative_rate": max(rates.values()),
        "cohort.repeat_rate": (n >= 2).sum() / len(n),
        # +1 pp completion = 1% of everyone who started a booking, valued at the campaign file's net booking value
        "scenario.completion_1pp_bookings": tot["start_booking"] * 0.01,
        "scenario.completion_1pp_revenue": tot["start_booking"] * 0.01 * abv,
    }


def app_facts() -> dict[str, dict]:
    from src.mi import demo_data, demo_loader
    from src.mi.analytics.bundle import compute_decision_pack
    from src.mi.db import connect, init_db
    from src.mi.repositories import Repository
    conn = connect(":memory:")
    init_db(conn)
    repo = Repository(conn)
    demo_data.seed_demo_brands(repo)
    w = repo.brand_by_name("Harborlight Voyages (fictional)")
    demo_loader.load_travel_demo(repo, w["id"])
    return compute_decision_pack(repo, w["id"], include_forecast=False).facts()


def main() -> int:
    ind, facts = independent(), app_facts()
    bad = 0
    print(f"{'fact':40} {'independent':>18} {'app':>18}  result")
    for k, v in ind.items():
        a = facts.get(k, {}).get("value")
        ok = a is not None and abs(a - v) <= max(1e-6, abs(v) * 1e-6)
        bad += not ok
        print(f"{k:40} {v:18,.6f} {a if a is None else round(a, 6):>18}  {'match' if ok else 'MISMATCH'}")
    print(f"\n{len(ind) - bad} of {len(ind)} match.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
