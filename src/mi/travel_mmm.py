"""Synthetic weekly marketing-mix series for the fictional Harborlight Voyages case (educational MMM prototype).

Why a separate file: the daily transactional files cover two years and their spend has no carryover built in. A
marketing mix model needs a longer weekly history, independent variation in each channel's spend, and a known
data-generating process so the fitted model can be checked against the truth. This module generates exactly that,
reproducibly (fixed seed), and writes the true parameters and weekly true contributions next to it.

Nothing here is real. The ground-truth file exists only because the data is synthetic; real MMM never has one.

Data-generating process (weekly, 2023-01-02 to 2025-12-22, 156 weeks):
    bookings_t = baseline_t + sum_c beta_c * hill(adstock_c,t; K_c, s_c) + noise_t
    adstock_c,t = (1 - theta_c) * spend_c,t + theta_c * adstock_c,t-1        (normalized geometric carryover, $000)
    hill(x; K, s) = x^s / (x^s + K^s)                                           (diminishing returns)
    baseline_t = level * trend * season * holiday * promo * price effect
    revenue_t = bookings_t * average booking value_t
Spend is planned with a seasonal pattern (partly correlated with demand, which is realistic confounding) plus
independent random flighting and a few planned dark weeks per channel, so each channel has variation of its own.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .travel_data import DATA_DIR, DATA_LABEL, promotion_active, us_holidays

MMM_SEED = 20230102
MMM_START = date(2023, 1, 2)          # a Monday
MMM_WEEKS = 156
MMM_FILE = "travel_mmm_weekly_synthetic.csv"
MMM_TRUTH_FILE = "travel_mmm_ground_truth_synthetic.csv"
CHANNELS = ["paid_search", "paid_social", "display", "affiliate"]
CHANNEL_LABELS = {"paid_search": "Paid Search", "paid_social": "Paid Social", "display": "Display", "affiliate": "Affiliate"}

# True parameters (spend in $000 per week). Chosen so average weekly volumes resemble the transactional files.
TRUE_PARAMS = {
    "paid_search": {"base_spend": 11.0, "theta": 0.25, "K": 11.0, "s": 1.2, "beta": 60.0, "season_follow": 0.5},
    "paid_social": {"base_spend": 7.3, "theta": 0.55, "K": 9.0, "s": 1.0, "beta": 32.0, "season_follow": 0.2},
    "display": {"base_spend": 1.6, "theta": 0.65, "K": 2.0, "s": 1.0, "beta": 8.0, "season_follow": 0.0},
    "affiliate": {"base_spend": 2.8, "theta": 0.10, "K": 4.0, "s": 1.0, "beta": 19.0, "season_follow": 0.3},
}
TRUE_BASE = {"level": 72.0, "trend_per_year": 0.04, "promo_lift_per_day": 0.025, "holiday_week_lift": 0.10,
             "price_elasticity": -0.8, "noise_sd": 5.0, "abv": 2650.0}


def adstock(x: np.ndarray, theta: float) -> np.ndarray:
    """Normalized geometric adstock: a steady spend level s converges to s, so K stays in spend units."""
    out = np.zeros(len(x))
    carry = 0.0
    for i, v in enumerate(np.asarray(x, dtype=float)):
        carry = (1 - theta) * v + theta * carry
        out[i] = carry
    return out


def hill(x: np.ndarray, K: float, s: float) -> np.ndarray:
    x = np.clip(np.asarray(x, dtype=float), 0.0, None)
    xs = np.power(x, s)
    return xs / (xs + K ** s)


def _season(d: date) -> float:
    doy = d.timetuple().tm_yday
    return 1.0 + 0.25 * math.cos(2 * math.pi * (doy - 30) / 365.25) + 0.08 * math.cos(4 * math.pi * (doy - 30) / 365.25)


def generate(seed: int = MMM_SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (weekly modelling data, weekly ground truth). Deterministic for a given seed."""
    rng = np.random.default_rng(seed)
    weeks = [MMM_START + timedelta(weeks=i) for i in range(MMM_WEEKS)]
    holidays = {}
    for y in {w.year for w in weeks} | {weeks[-1].year + 1}:
        holidays.update(us_holidays(y))
    season = np.array([np.mean([_season(w + timedelta(days=k)) for k in range(7)]) for w in weeks])
    promo_days = np.array([sum(promotion_active(w + timedelta(days=k)) for k in range(7)) for w in weeks])
    holiday_days = np.array([sum((w + timedelta(days=k)) in holidays for k in range(7)) for w in weeks])
    trend = np.array([1 + TRUE_BASE["trend_per_year"] * i / 52 for i in range(MMM_WEEKS)])
    # External control: competitor price index (AR(1) around 1.0). Higher = competitors more expensive.
    pi = np.empty(MMM_WEEKS)
    pi[0] = 1.0
    for i in range(1, MMM_WEEKS):
        pi[i] = 1.0 + 0.8 * (pi[i - 1] - 1.0) + rng.normal(0, 0.02)

    spend = {}
    for c, p in TRUE_PARAMS.items():
        plan = 1.0 + p["season_follow"] * (season - 1.0) / 0.25 * 0.25
        flight = np.exp(rng.normal(0, 0.35, MMM_WEEKS))
        dark = np.zeros(MMM_WEEKS, dtype=bool)
        dark[rng.choice(MMM_WEEKS, size=6, replace=False)] = True     # planned pauses: ~2 per year
        if c == "display":                                             # display runs in bursts
            on = np.zeros(MMM_WEEKS, dtype=bool)
            i = 0
            while i < MMM_WEEKS:
                length = int(rng.integers(3, 8))
                on[i:i + length] = rng.random() < 0.6
                i += length
            dark |= ~on
        s = p["base_spend"] * plan * flight
        s[dark] = 0.0
        spend[c] = np.round(s, 3)

    truth = pd.DataFrame({"week_start": [w.isoformat() for w in weeks]})
    media_total = np.zeros(MMM_WEEKS)
    for c, p in TRUE_PARAMS.items():
        contrib = p["beta"] * hill(adstock(spend[c], p["theta"]), p["K"], p["s"])
        truth[f"true_contrib_{c}"] = contrib
        media_total += contrib
    baseline = (TRUE_BASE["level"] * trend * season * (1 + TRUE_BASE["promo_lift_per_day"] * promo_days)
                * (1 + TRUE_BASE["holiday_week_lift"] * (holiday_days > 0)) * np.power(pi, -TRUE_BASE["price_elasticity"]))
    truth["true_baseline"] = baseline
    bookings = np.maximum(0, np.round(baseline + media_total + rng.normal(0, TRUE_BASE["noise_sd"], MMM_WEEKS)))
    abv = TRUE_BASE["abv"] * (1 + 0.05 * (season - 1.0)) * np.exp(rng.normal(0, 0.03, MMM_WEEKS))
    revenue = np.round(bookings * abv, 2)
    truth["true_media_bookings"] = media_total

    data = pd.DataFrame({"week_start": [w.isoformat() for w in weeks]})
    for c in CHANNELS:
        data[f"spend_{c}"] = np.round(spend[c] * 1000, 2)      # dollars in the file
    data["promo_days"] = promo_days
    data["holiday_days"] = holiday_days
    data["competitor_price_index"] = np.round(pi, 4)
    data["bookings"] = bookings.astype(int)
    data["revenue"] = revenue
    data["data_label"] = DATA_LABEL
    truth["data_label"] = DATA_LABEL
    return data, truth


def true_parameters_table() -> pd.DataFrame:
    return pd.DataFrame([{"channel": CHANNEL_LABELS[c], **{k: v for k, v in p.items() if k != "season_follow"}}
                         for c, p in TRUE_PARAMS.items()])


def write_mmm_files(directory: Path | str = DATA_DIR) -> list[Path]:
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    data, truth = generate()
    paths = [out / MMM_FILE, out / MMM_TRUTH_FILE]
    data.to_csv(paths[0], index=False)
    truth.to_csv(paths[1], index=False)
    return paths


def read_mmm(directory: Path | str = DATA_DIR) -> pd.DataFrame:
    path = Path(directory) / MMM_FILE
    if not path.exists():
        write_mmm_files(directory)
    df = pd.read_csv(path)
    df["week_start"] = pd.to_datetime(df["week_start"])
    return df


if __name__ == "__main__":  # python -m src.mi.travel_mmm
    for p in write_mmm_files():
        print("wrote", p)
