"""Deterministic KPI engine. No AI is involved in any number produced here.

All ratios go through safe_div, which returns None (never inf/NaN/0) when the
denominator is zero or missing. "None" is shown as "n/a" in the UI.
"""

from __future__ import annotations

import math
import re
from typing import Any

import pandas as pd

SUM_COLS = ["impressions", "clicks", "sessions", "orders", "revenue", "spend"]

# ROAS is only meaningful where revenue is attributed to *advertising* spend. Channels are matched
# by keyword; users can override the eligible set in the dashboard. Email, organic and direct
# channels still get revenue-to-spend (descriptive) but never a ROAS.
ROAS_KEYWORDS = ("paid", "ads", "ad ", "display", "shopping", "affiliate", "influencer", "sponsored", "ppc", "cpc", "cpm")


def default_roas_channels(channels) -> set[str]:
    return {c for c in channels if any(k in str(c).lower() + " " for k in ROAS_KEYWORDS)}


def safe_div(numerator: Any, denominator: Any) -> float | None:
    try:
        if numerator is None or denominator is None:
            return None
        n, d = float(numerator), float(denominator)
    except (TypeError, ValueError):
        return None
    if math.isnan(n) or math.isnan(d) or d == 0:
        return None
    return n / d


def compute_kpis(df: pd.DataFrame, roas_channels: set[str] | None = None) -> dict[str, float | None]:
    """KPI set for any slice of the cleaned dataframe.

    roas_channels: channels where ROAS is valid. None = auto-detect advertising channels by name.
    """
    if df is None or len(df) == 0:
        base = {c: 0.0 for c in SUM_COLS}
    else:
        base = {c: float(df[c].sum()) for c in SUM_COLS}
    paid_rev = paid_spend = 0.0
    if df is not None and len(df):
        eligible = roas_channels if roas_channels is not None else default_roas_channels(df["channel"].unique())
        spend_rows = df[(df["spend"] > 0) & (df["channel"].isin(eligible))]
        paid_rev, paid_spend = float(spend_rows["revenue"].sum()), float(spend_rows["spend"].sum())
    new_customers = None
    if df is not None and len(df) and "new_customers" in df.columns:
        nc = df["new_customers"].dropna()
        new_customers = float(nc.sum()) if len(nc) else None
    return {
        **base,
        "ctr": safe_div(base["clicks"], base["impressions"]),
        "click_to_session_rate": safe_div(base["sessions"], base["clicks"]),
        "conversion_rate": safe_div(base["orders"], base["sessions"]),
        "aov": safe_div(base["revenue"], base["orders"]),
        "cpa": safe_div(base["spend"], base["orders"]),
        "revenue_to_spend": safe_div(base["revenue"], base["spend"]),
        # ROAS only over rows with ad spend (platform-attributed revenue assumption).
        "roas_paid": safe_div(paid_rev, paid_spend),
        "paid_spend": paid_spend,
        "new_customers": new_customers,
        # Marketing-spend-only cost per new customer; NOT a full CAC.
        "marketing_cost_per_new_customer": safe_div(base["spend"], new_customers) if new_customers else None,
    }


def by_dimension(df: pd.DataFrame, column: str, roas_channels: set[str] | None = None) -> pd.DataFrame:
    rows = []
    eligible = roas_channels if roas_channels is not None else default_roas_channels(df["channel"].unique())
    for key, g in df.groupby(column, sort=True):
        k = compute_kpis(g, eligible)
        k[column] = key
        rows.append(k)
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    cols = [column, "impressions", "clicks", "sessions", "orders", "revenue", "spend",
            "ctr", "conversion_rate", "aov", "cpa", "revenue_to_spend", "roas_paid"]
    return out[cols].sort_values("revenue", ascending=False).reset_index(drop=True)


def by_channel(df: pd.DataFrame, roas_channels: set[str] | None = None) -> pd.DataFrame:
    return by_dimension(df, "channel", roas_channels)


def by_campaign(df: pd.DataFrame, roas_channels: set[str] | None = None) -> pd.DataFrame:
    out = by_dimension(df, "campaign_id", roas_channels)
    if out.empty:
        return out
    channels = df.groupby("campaign_id")["channel"].agg(lambda s: ", ".join(sorted(set(s))))
    out.insert(1, "channels", out["campaign_id"].map(channels))
    return out


def trend(df: pd.DataFrame, freq: str = "W") -> pd.DataFrame:
    """Revenue/spend/orders over time. freq: 'D' daily, 'W' weekly (week starting Monday)."""
    if df.empty:
        return pd.DataFrame(columns=["period", "revenue", "spend", "orders", "sessions", "conversion_rate"])
    d = df.copy()
    d["period"] = d["date"].dt.to_period(freq).dt.start_time
    g = d.groupby("period")[["revenue", "spend", "orders", "sessions", "clicks", "impressions"]].sum().reset_index()
    g["conversion_rate"] = [safe_div(o, s) for o, s in zip(g["orders"], g["sessions"])]
    g["ctr"] = [safe_div(c, i) for c, i in zip(g["clicks"], g["impressions"])]
    return g


def _slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", str(value)).strip("_")


FORMATS = {
    "impressions": "int", "clicks": "int", "sessions": "int", "orders": "int",
    "revenue": "currency", "spend": "currency", "paid_spend": "currency",
    "aov": "currency", "cpa": "currency", "marketing_cost_per_new_customer": "currency",
    "ctr": "pct", "conversion_rate": "pct", "click_to_session_rate": "pct",
    "revenue_to_spend": "ratio", "roas_paid": "ratio", "new_customers": "int",
}
LABELS = {
    "impressions": "Impressions", "clicks": "Clicks", "sessions": "Sessions", "orders": "Orders",
    "revenue": "Revenue", "spend": "Spend", "paid_spend": "Advertising spend (channels where ROAS applies)", "aov": "Average order value",
    "cpa": "Cost per order", "ctr": "Click through rate", "conversion_rate": "Conversion rate (orders / sessions)",
    "click_to_session_rate": "Clicks to sessions rate", "revenue_to_spend": "Revenue / spend ratio",
    "roas_paid": "ROAS (advertising channels only)", "new_customers": "New customers",
    "marketing_cost_per_new_customer": "Marketing cost per new customer (not full CAC)",
}


def fmt(value: float | None, kind: str) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    if kind == "currency":
        return f"${value:,.2f}"
    if kind == "pct":
        return f"{value * 100:.2f}%"
    if kind == "ratio":
        return f"{value:.2f}x"
    if kind == "int":
        return f"{value:,.0f}"
    return f"{value:,.2f}"


def build_facts(df: pd.DataFrame, max_campaigns: int = 12, roas_channels: set[str] | None = None) -> dict[str, dict]:
    """Verified fact table: fact_id -> {label, value, kind, display}.

    This is the ONLY source of numbers the AI analyst may cite, and the UI renders
    placeholders like {{overall.revenue}} from it. fact IDs are stable and human-readable.
    """
    facts: dict[str, dict] = {}

    def add(fid: str, label: str, value: float | None, kind: str) -> None:
        facts[fid] = {"label": label, "value": None if value is None else float(value), "kind": kind,
                      "display": fmt(value, kind)}

    overall = compute_kpis(df, roas_channels)
    for key, value in overall.items():
        if key in LABELS:
            add(f"overall.{key}", f"Overall {LABELS[key].lower()}", value, FORMATS[key])
    add("overall.days", "Distinct days in data", float(df["date"].dt.date.nunique()) if len(df) else 0.0, "int")
    if len(df):
        facts["overall.date_start"] = {"label": "First date", "value": None, "kind": "text",
                                       "display": df["date"].min().strftime("%Y-%m-%d")}
        facts["overall.date_end"] = {"label": "Last date", "value": None, "kind": "text",
                                     "display": df["date"].max().strftime("%Y-%m-%d")}
    for _, row in by_channel(df, roas_channels).iterrows():
        slug = _slug(row["channel"])
        for key in ["revenue", "spend", "orders", "sessions", "conversion_rate", "aov", "cpa", "ctr",
                    "revenue_to_spend", "roas_paid"]:
            add(f"channel.{slug}.{key}", f"{row['channel']} {LABELS[key].lower()}", row[key], FORMATS[key])
    camp = by_campaign(df, roas_channels).head(max_campaigns)
    for _, row in camp.iterrows():
        slug = _slug(row["campaign_id"])
        for key in ["revenue", "spend", "orders", "conversion_rate", "revenue_to_spend"]:
            add(f"campaign.{slug}.{key}", f"Campaign {row['campaign_id']} {LABELS[key].lower()}", row[key], FORMATS[key])

    # Period-over-period change on revenue (last half vs first half) as a descriptive fact only.
    if len(df) and df["date"].dt.date.nunique() >= 14:
        mid = df["date"].min() + (df["date"].max() - df["date"].min()) / 2
        first, second = df[df["date"] <= mid], df[df["date"] > mid]
        r1, r2 = float(first["revenue"].sum()), float(second["revenue"].sum())
        change = safe_div(r2 - r1, r1)
        add("trend.revenue_second_half_vs_first_half", "Revenue change, second half of period vs first half", change, "pct")
    return facts


def facts_for_prompt(facts: dict[str, dict]) -> list[dict]:
    """Compact fact list passed to the AI (ids, labels, display values only)."""
    return [{"id": k, "label": v["label"], "value": v["display"]} for k, v in facts.items()]


PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_.\-]+)\s*\}\}")


def render_with_facts(text: str, facts: dict[str, dict]) -> tuple[str, list[str], list[str]]:
    """Replace {{fact_id}} with verified display values.

    Returns (rendered_text, used_fact_ids, unknown_fact_ids). Unknown placeholders are
    replaced with '[unverified]' so an invented ID can never show a made-up number.
    """
    used, unknown = [], []

    def repl(match: re.Match) -> str:
        fid = match.group(1)
        if fid in facts:
            used.append(fid)
            return facts[fid]["display"]
        unknown.append(fid)
        return "[unverified]"

    return PLACEHOLDER.sub(repl, text), used, unknown


_NUMBER = re.compile(r"(?<![A-Za-z_.{])\$?\d[\d,]*(?:\.\d+)?%?x?")


def find_untraced_numbers(text: str) -> list[str]:
    """Performance-style numbers written literally in AI text (outside {{placeholders}}).

    Flags currency, percentages, multiples ('3.2x'), decimals, comma-grouped numbers and
    numbers with 3+ digits (except plausible years). Small bare integers such as '14 days'
    or '2 variants' are treated as plan parameters, not performance claims.
    """
    stripped = PLACEHOLDER.sub(" ", text)
    flagged = []
    for m in _NUMBER.finditer(stripped):
        token = m.group(0)
        digits = token.strip("$%x").replace(",", "")
        if not digits or not any(ch.isdigit() for ch in digits):
            continue
        is_year = re.fullmatch(r"(19|20)\d{2}", digits) is not None
        special = token.startswith("$") or token.endswith(("%", "x")) or "." in digits or "," in token
        if special or (len(digits) >= 3 and not is_year):
            flagged.append(token)
    return flagged
