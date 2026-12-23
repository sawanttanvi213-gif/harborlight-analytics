"""Period comparisons (year over year, month over month, week over week, custom) and revenue-driver decomposition.

Revenue = visitors x conversion rate x average booking value. The change in revenue between two periods is split
into a traffic effect, a conversion effect and a booking-value effect with the logarithmic mean Divisia index (LMDI),
which reconciles exactly to the total change (no unexplained residual) whenever all three factors are positive.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

from .kpis import safe_div
from .yoy import METRICS, prior_window

MODES = {"yoy": "Year over year", "mom": "Month over month", "wow": "Week over week", "custom": "Custom periods"}
PAID_EXCLUDE = {"organic search", "organic", "direct", "email", "referral"}


def comparison_window(mode: str, start: date, end: date) -> tuple[date, date]:
    if mode == "yoy":
        return prior_window(start, end)
    if mode == "wow":
        return start - timedelta(days=7), end - timedelta(days=7)
    if mode == "mom":
        ps = (pd.Timestamp(start) - pd.DateOffset(months=1)).date()
        pe = (pd.Timestamp(end) - pd.DateOffset(months=1)).date()
        # A full calendar month compares with the full previous month (different lengths are flagged).
        if start.day == 1 and (end + timedelta(days=1)).day == 1:
            pe = start - timedelta(days=1)
            ps = pe.replace(day=1)
        return ps, pe
    raise ValueError("Use custom windows for mode 'custom'.")


def paid_mask(df: pd.DataFrame) -> pd.Series:
    """Paid channels are those with spend that are not owned/organic. ROAS is never computed for unpaid channels."""
    has_spend = df.groupby("channel")["spend"].transform("sum") > 0
    return has_spend & ~df["channel"].str.lower().isin(PAID_EXCLUDE)


def summary(df: pd.DataFrame) -> dict:
    tot = {m: float(df[m].sum()) if len(df) else 0.0 for m in METRICS}
    paid = df[paid_mask(df)] if len(df) else df
    paid_rev, paid_spend = (float(paid["revenue"].sum()), float(paid["spend"].sum())) if len(paid) else (0.0, 0.0)
    return {**tot,
            "conversion_rate": safe_div(tot["conversions"], tot["visitors"]),
            "avg_booking_value": safe_div(tot["revenue"], tot["conversions"]),
            "revenue_per_visitor": safe_div(tot["revenue"], tot["visitors"]),
            "paid_revenue": paid_rev, "paid_spend": paid_spend,
            "roas_paid": safe_div(paid_rev, paid_spend)}


RATE_KEYS = {"conversion_rate"}
LABELS = [("revenue", "Revenue", "currency"), ("spend", "Advertising and programme spend", "currency"),
          ("conversions", "Bookings", "int"), ("visitors", "Visitors", "int"),
          ("conversion_rate", "Conversion rate", "pct"), ("avg_booking_value", "Average booking value", "currency"),
          ("revenue_per_visitor", "Revenue per visitor", "currency"), ("roas_paid", "ROAS (paid channels only)", "ratio")]


def _window(df: pd.DataFrame, s: date, e: date) -> pd.DataFrame:
    return df[(df["date"].dt.date >= s) & (df["date"].dt.date <= e)]


def missing_dates(df: pd.DataFrame, s: date, e: date) -> list[date]:
    have = set(df["date"].dt.date.unique())
    days = [s + timedelta(days=i) for i in range((e - s).days + 1)]
    return [d for d in days if d not in have]


def lmdi(r0: float, r1: float, f0: dict[str, float], f1: dict[str, float]) -> dict[str, float] | None:
    """Exact additive decomposition of r1 - r0 where r = product of factors. None if any factor is not positive."""
    if min(list(f0.values()) + list(f1.values())) <= 0 or r0 <= 0 or r1 <= 0:
        return None
    L = (r1 - r0) / (math.log(r1) - math.log(r0)) if abs(r1 - r0) > 1e-12 else r1
    return {k: L * math.log(f1[k] / f0[k]) for k in f0}


@dataclass
class PeriodComparison:
    mode: str
    current_window: tuple[date, date]
    prior_window: tuple[date, date]
    current: dict
    prior: dict | None
    table: pd.DataFrame
    drivers: pd.DataFrame | None
    notes: list[str] = field(default_factory=list)
    status: str = "ok"


def compare(df: pd.DataFrame, start: date, end: date, mode: str = "yoy",
            prior: tuple[date, date] | None = None) -> PeriodComparison:
    if end < start:
        raise ValueError("The end date is before the start date.")
    ps, pe = prior if mode == "custom" and prior else comparison_window(mode, start, end)
    if pe >= start and mode != "custom":
        raise ValueError("The comparison period overlaps the selected period; choose a shorter window.")
    cur_df, pri_df = _window(df, start, end), _window(df, ps, pe)
    cur, pri = summary(cur_df), (summary(pri_df) if len(pri_df) else None)
    notes, status = [], "ok"
    dmin, dmax = df["date"].dt.date.min(), df["date"].dt.date.max()
    cur_days, pri_days = (end - start).days + 1, (pe - ps).days + 1
    if start < dmin or end > dmax:
        notes.append(f"Partial period: the selected window runs outside the data ({dmin} to {dmax}).")
        status = "partial"
    if pri is None:
        notes.append("No data in the comparison period. Changes are not available, and nothing is estimated.")
        status = "no_prior_data"
    elif ps < dmin or pe > dmax:
        notes.append(f"Partial comparison period: it runs outside the data ({dmin} to {dmax}).")
        status = "partial"
    for label, (s_, e_), sub in (("selected", (start, end), cur_df), ("comparison", (ps, pe), pri_df)):
        miss = missing_dates(df, max(s_, dmin), min(e_, dmax)) if len(df) else []
        if miss:
            notes.append(f"{len(miss)} date(s) in the {label} period have no rows (first {miss[0]}). Totals exclude them.")
    if cur_days != pri_days:
        notes.append(f"The periods have different lengths ({cur_days} vs {pri_days} days). Totals are not like for like; "
                     f"compare per-day values.")
    rows = []
    for key, label, kind in LABELS:
        c = cur.get(key)
        p = None if pri is None else pri.get(key)
        if key in RATE_KEYS:
            change, unit = (None if c is None or p is None else (c - p) * 100), "pp"
        else:
            change, unit = (None if c is None or p in (None, 0) else (c - p) / p), "pct"
        rows.append({"metric": label, "key": key, "kind": kind, "current": c, "prior": p, "change": change,
                     "change_unit": unit})
    table = pd.DataFrame(rows)
    drivers = None
    if pri is not None:
        f0 = {"traffic": pri["visitors"], "conversion": pri["conversion_rate"] or 0, "booking_value": pri["avg_booking_value"] or 0}
        f1 = {"traffic": cur["visitors"], "conversion": cur["conversion_rate"] or 0, "booking_value": cur["avg_booking_value"] or 0}
        d = lmdi(pri["revenue"], cur["revenue"], f0, f1)
        if d is not None:
            drivers = pd.DataFrame([
                {"driver": "Traffic (visitors)", "effect": d["traffic"]},
                {"driver": "Conversion rate", "effect": d["conversion"]},
                {"driver": "Average booking value", "effect": d["booking_value"]},
            ])
            drivers["share_of_change"] = drivers["effect"] / (cur["revenue"] - pri["revenue"]) if cur["revenue"] != pri["revenue"] else None
        else:
            notes.append("Revenue drivers cannot be split because a factor is zero in one period.")
    return PeriodComparison(mode=mode, current_window=(start, end), prior_window=(ps, pe), current=cur, prior=pri,
                            table=table, drivers=drivers, notes=notes, status=status)


def segment_decomposition(df: pd.DataFrame, cmp: PeriodComparison, column: str) -> pd.DataFrame:
    """Revenue change by segment; the segment changes add up exactly to the total change."""
    (s, e), (ps, pe) = cmp.current_window, cmp.prior_window
    cur = _window(df, s, e).groupby(column)["revenue"].sum()
    pri = _window(df, ps, pe).groupby(column)["revenue"].sum()
    t = pd.DataFrame({"current": cur, "prior": pri}).fillna(0.0)
    t["change"] = t["current"] - t["prior"]
    total = t["change"].sum()
    t["share_of_change"] = t["change"] / total if total else None
    t["growth"] = [(c - p) / p if p else None for c, p in zip(t["current"], t["prior"])]
    return t.reset_index().rename(columns={column: "segment"}).sort_values("change", ascending=False)


def channel_table(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Channel performance; ROAS only for paid channels (owned and organic channels show n/a)."""
    w = _window(df, start, end)
    pm = paid_mask(w)
    g = w.assign(paid=pm).groupby("channel").agg(visitors=("visitors", "sum"), bookings=("conversions", "sum"),
                                                 revenue=("revenue", "sum"), spend=("spend", "sum"), paid=("paid", "max"))
    g["conversion_rate"] = g["bookings"] / g["visitors"].where(g["visitors"] > 0)
    g["revenue_per_visitor"] = g["revenue"] / g["visitors"].where(g["visitors"] > 0)
    g["roas"] = [r / s if p and s > 0 else None for r, s, p in zip(g["revenue"], g["spend"], g["paid"])]
    g["cost_per_booking"] = [s / b if p and b > 0 else None for s, b, p in zip(g["spend"], g["bookings"], g["paid"])]
    return g.reset_index().sort_values("revenue", ascending=False)
