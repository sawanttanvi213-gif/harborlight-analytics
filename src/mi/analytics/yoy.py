"""Year-over-year comparison of equivalent date ranges. Deterministic; no AI.

Definitions
- Prior-year window = the selected window shifted back one calendar year with pandas DateOffset(years=1).
  A leap day (Feb 29) has no prior-year twin and maps to Feb 28, so the two windows can differ by one day.
  When they differ, per-day averages are reported next to totals and a note explains why.
- Growth = (current - prior) / prior. It is None ("n/a") when the prior value is zero or missing.
- Conversion-rate change is reported in percentage points (pp): (current rate - prior rate) x 100.
- Coverage = distinct dates with data / calendar days in the window. Partial coverage is flagged, never filled.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from .kpis import safe_div

METRICS = ["revenue", "spend", "conversions", "visitors"]


def from_performance(df: pd.DataFrame) -> pd.DataFrame:
    """Map a validated campaign-performance frame onto the analytics schema used here."""
    out = df.rename(columns={"sessions": "visitors", "orders": "conversions", "campaign_id": "campaign"}).copy()
    for col in ("customer_type", "offer_type"):
        if col not in out.columns:
            out[col] = "not recorded"
    return out


def apply_filters(df: pd.DataFrame, channels=None, campaigns=None, customer_types=None, offer_types=None) -> pd.DataFrame:
    """Dimension filters (date filtering happens in yoy_compare so the prior window can be found)."""
    mask = pd.Series(True, index=df.index)
    for col, values in (("channel", channels), ("campaign", campaigns), ("customer_type", customer_types),
                        ("offer_type", offer_types)):
        if values is not None:
            mask &= df[col].isin(list(values))
    return df[mask]


def prior_window(start: date, end: date) -> tuple[date, date]:
    ps = (pd.Timestamp(start) - pd.DateOffset(years=1)).date()
    pe = (pd.Timestamp(end) - pd.DateOffset(years=1)).date()
    return ps, pe


def _contains_leap_day(start: date, end: date) -> bool:
    for y in range(start.year, end.year + 1):
        try:
            d = date(y, 2, 29)
        except ValueError:
            continue
        if start <= d <= end:
            return True
    return False


def summarize(df: pd.DataFrame) -> dict[str, float | None]:
    tot = {m: float(df[m].sum()) if len(df) else 0.0 for m in METRICS}
    return {
        **tot,
        "conversion_rate": safe_div(tot["conversions"], tot["visitors"]),
        "avg_booking_value": safe_div(tot["revenue"], tot["conversions"]),
        "revenue_per_spend": safe_div(tot["revenue"], tot["spend"]),
    }


@dataclass
class YoYResult:
    current_window: tuple[date, date]
    prior_window: tuple[date, date]
    current: dict
    prior: dict | None
    changes: dict
    current_days: int
    prior_days: int
    current_coverage: float | None
    prior_coverage: float | None
    notes: list[str] = field(default_factory=list)
    status: str = "ok"            # ok | no_prior_data | partial_prior | no_current_data

    def to_table(self) -> pd.DataFrame:
        rows = []
        for key, label in [("revenue", "Revenue"), ("spend", "Spend"), ("conversions", "Bookings / conversions"),
                           ("visitors", "Visitors"), ("conversion_rate", "Conversion rate"),
                           ("avg_booking_value", "Average booking value")]:
            rows.append({"metric": label, "key": key, "current": self.current.get(key),
                         "prior": None if self.prior is None else self.prior.get(key),
                         "change": self.changes.get(key)})
        return pd.DataFrame(rows)


def _coverage(df: pd.DataFrame, start: date, end: date) -> tuple[int, float | None]:
    days = (end - start).days + 1
    if days <= 0:
        return 0, None
    present = df["date"].dt.date.nunique() if len(df) else 0
    return days, present / days


def yoy_compare(df: pd.DataFrame, start: date, end: date) -> YoYResult:
    if end < start:
        raise ValueError("The end date is before the start date.")
    ps, pe = prior_window(start, end)
    d = df["date"].dt.date
    cur = df[(d >= start) & (d <= end)]
    pri = df[(d >= ps) & (d <= pe)]
    cur_days, cur_cov = _coverage(cur, start, end)
    pri_days, pri_cov = _coverage(pri, ps, pe)
    notes: list[str] = []
    status = "ok"
    current = summarize(cur)
    prior = summarize(pri) if len(pri) else None
    if not len(cur):
        status = "no_current_data"
        notes.append("No rows fall in the selected window.")
    if prior is None:
        status = "no_prior_data" if status == "ok" else status
        notes.append(f"No data exists for the prior-year window {ps} to {pe}, so growth cannot be calculated. "
                     "Nothing has been estimated or filled in.")
    elif pri_cov is not None and pri_cov < 1:
        status = "partial_prior"
        notes.append(f"The prior-year window has data on only {round(pri_cov * pri_days)} of {pri_days} days. "
                     "Growth compares unequal coverage; read it with caution.")
    if cur_cov is not None and len(cur) and cur_cov < 1:
        notes.append(f"The selected window has data on only {round(cur_cov * cur_days)} of {cur_days} days.")
    if cur_days != pri_days or _contains_leap_day(start, end) or _contains_leap_day(ps, pe):
        notes.append(f"Leap-year adjustment: the selected window has {cur_days} day(s) and the prior-year window "
                     f"{pri_days}. Feb 29 has no twin in a non-leap year and maps to Feb 28. Per-day averages are shown "
                     "to compare like with like.")

    changes: dict[str, float | None] = {}
    for key in ["revenue", "spend", "conversions", "visitors", "avg_booking_value"]:
        changes[key] = None if prior is None or current.get(key) is None or prior.get(key) is None \
            else safe_div(current[key] - prior[key], prior[key])
    cr_c = current.get("conversion_rate")
    cr_p = prior.get("conversion_rate") if prior else None
    changes["conversion_rate"] = None if cr_c is None or cr_p is None else (cr_c - cr_p) * 100   # percentage points
    if prior is not None:
        current["revenue_per_day"] = safe_div(current["revenue"], cur_days)
        prior["revenue_per_day"] = safe_div(prior["revenue"], pri_days)
        changes["revenue_per_day"] = None if prior["revenue_per_day"] is None or current["revenue_per_day"] is None \
            else safe_div(current["revenue_per_day"] - prior["revenue_per_day"], prior["revenue_per_day"])
    return YoYResult((start, end), (ps, pe), current, prior, changes, cur_days, pri_days, cur_cov, pri_cov, notes, status)


def yoy_by(df: pd.DataFrame, start: date, end: date, column: str) -> pd.DataFrame:
    """YoY per value of a dimension (e.g. channel). Values present in only one year still get a row."""
    rows = []
    for value in sorted(df[column].dropna().unique()):
        r = yoy_compare(df[df[column] == value], start, end)
        p = r.prior or {}
        rows.append({column: value, "revenue": r.current["revenue"], "revenue_prior": p.get("revenue"),
                     "revenue_growth": r.changes.get("revenue"), "conversions": r.current["conversions"],
                     "conversions_prior": p.get("conversions"), "conversion_rate": r.current["conversion_rate"],
                     "conversion_rate_prior": p.get("conversion_rate"), "conversion_rate_pp": r.changes.get("conversion_rate"),
                     "spend": r.current["spend"], "spend_prior": p.get("spend")})
    return pd.DataFrame(rows)


def monthly_series(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Monthly revenue for the selected window and the prior-year window, aligned by month-of-window."""
    ps, pe = prior_window(start, end)
    out = []
    for label, s, e in (("Selected period", start, end), ("Prior year", ps, pe)):
        d = df[(df["date"].dt.date >= s) & (df["date"].dt.date <= e)]
        if d.empty:
            continue
        g = d.groupby(d["date"].dt.to_period("M"))[["revenue", "conversions", "visitors"]].sum().reset_index()
        g["month"] = g["date"].dt.strftime("%b")
        g["conversion_rate"] = [safe_div(c, v) for c, v in zip(g["conversions"], g["visitors"])]
        g["series"] = label
        out.append(g.drop(columns=["date"]))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(
        columns=["month", "revenue", "conversions", "visitors", "conversion_rate", "series"])
