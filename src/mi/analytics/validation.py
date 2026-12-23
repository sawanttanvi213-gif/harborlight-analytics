"""Validation of uploaded campaign-performance CSVs.

Policy: structural problems (missing required columns, unreadable file, no usable
rows) are *blocking errors*. Row-level problems (bad dates, non-numeric or negative
values, impossible funnels, duplicates) cause the offending rows to be excluded from
analysis and are reported with counts, so nothing is silently dropped or "fixed".
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import pandas as pd

REQUIRED = ["date", "campaign_id", "channel", "impressions", "clicks", "sessions", "orders", "revenue", "spend"]
NUMERIC = ["impressions", "clicks", "sessions", "orders", "revenue", "spend"]
OPTIONAL = ["new_customers", "objective", "device", "segment", "customer_type", "offer_type", "promotion_active",
            "discount_cost", "gross_booking_value"]
OPTIONAL_NUMERIC = ["new_customers", "promotion_active", "discount_cost", "gross_booking_value"]
# Optional breakdown columns: when present, one row per date/campaign/channel AND these values is expected.
DIMENSION_COLS = ["customer_type", "offer_type", "device", "segment"]
INTEGER_COLS = ["impressions", "clicks", "sessions", "orders"]

ALIASES = {
    "date": ["date", "day", "report_date"],
    "campaign_id": ["campaign_id", "campaign", "campaignid", "campaign_name"],
    "channel": ["channel", "source_channel", "marketing_channel"],
    "impressions": ["impressions", "impr", "views"],
    "clicks": ["clicks", "link_clicks"],
    "sessions": ["sessions", "visitors", "visits", "sessions_or_visitors"],
    "orders": ["orders", "conversions", "purchases", "orders_or_conversions", "inquiries", "bookings"],
    "revenue": ["revenue", "sales", "revenue_usd"],
    "spend": ["spend", "cost", "ad_spend", "spend_usd"],
    "new_customers": ["new_customers", "new_buyers"],
    "objective": ["objective", "campaign_objective"],
    "device": ["device"],
    "segment": ["segment", "customer_segment"],
    "customer_type": ["customer_type"],
    "offer_type": ["offer_type", "offer"],
    "promotion_active": ["promotion_active", "promo_active"],
    "discount_cost": ["discount_cost", "discount"],
}

DATA_GRANULARITY_NOTE = (
    "One row per date, campaign_id and channel, with daily totals as the platform reports them."
)


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)       # blocking
    warnings: list[str] = field(default_factory=list)     # non-blocking
    info: list[str] = field(default_factory=list)
    rows_in: int = 0
    rows_used: int = 0
    rows_excluded: int = 0
    channel_merges: dict[str, list[str]] = field(default_factory=dict)
    optional_columns_present: list[str] = field(default_factory=list)

    @property
    def is_usable(self) -> bool:
        return not self.errors and self.rows_used > 0

    def to_dict(self) -> dict:
        return {
            "errors": self.errors, "warnings": self.warnings, "info": self.info,
            "rows_in": self.rows_in, "rows_used": self.rows_used, "rows_excluded": self.rows_excluded,
            "channel_merges": self.channel_merges, "optional_columns_present": self.optional_columns_present,
            "is_usable": self.is_usable,
        }


def _norm_col(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def _channel_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def read_csv_text(text: str) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, skipinitialspace=True)


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Map flexible headers onto the canonical schema."""
    normalized = {_norm_col(c): c for c in df.columns}
    rename = {}
    for canon, options in ALIASES.items():
        for opt in options:
            if opt in normalized and canon not in rename.values():
                rename[normalized[opt]] = canon
                break
    return df.rename(columns=rename)


def canonicalize_channels(series: pd.Series) -> tuple[pd.Series, dict[str, list[str]]]:
    """Merge spelling variants ('Email', 'email ', 'E-mail') onto the most common spelling."""
    cleaned = series.astype(str).str.strip()
    groups: dict[str, list[str]] = {}
    for value in cleaned.unique():
        groups.setdefault(_channel_key(value), []).append(value)
    counts = cleaned.value_counts()
    mapping, merges = {}, {}
    for variants in groups.values():
        canonical = max(variants, key=lambda v: (counts[v], v == v.title(), v))
        for v in variants:
            mapping[v] = canonical
        if len(variants) > 1:
            merges[canonical] = sorted(v for v in variants if v != canonical)
    return cleaned.map(mapping), merges


def validate_performance_csv(text: str) -> tuple[pd.DataFrame | None, ValidationReport]:
    """Validate raw CSV text. Returns (clean dataframe or None, report)."""
    report = ValidationReport()
    try:
        raw = read_csv_text(text)
    except Exception as exc:  # malformed CSV
        report.errors.append(f"The file could not be read as CSV ({type(exc).__name__}). Export it again as UTF-8 CSV.")
        return None, report
    if raw.empty:
        report.errors.append("The file has a header but no data rows.")
        return None, report

    df = normalize_columns(raw)
    report.rows_in = len(df)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        report.errors.append(
            "Missing required column(s): " + ", ".join(missing) +
            ". Download the sample file or data dictionary to see the expected headers.")
        return None, report
    report.optional_columns_present = [c for c in OPTIONAL if c in df.columns]
    keep = REQUIRED + report.optional_columns_present
    df = df[keep].copy()
    df["_row"] = range(2, len(df) + 2)  # spreadsheet row number (header = row 1)
    bad = pd.Series(False, index=df.index)

    # Missing values in required fields (blank strings).
    for col in REQUIRED:
        blank = df[col].astype(str).str.strip() == ""
        if blank.any():
            report.warnings.append(f"{int(blank.sum())} row(s) have a blank '{col}' and were excluded "
                                   f"(first at row {int(df.loc[blank, '_row'].iloc[0])}).")
            bad |= blank

    # Dates.
    dates = pd.to_datetime(df["date"], errors="coerce", format="mixed")
    bad_dates = dates.isna() & ~(df["date"].astype(str).str.strip() == "")
    if bad_dates.any():
        report.warnings.append(f"{int(bad_dates.sum())} row(s) have an unreadable date and were excluded "
                               f"(first at row {int(df.loc[bad_dates, '_row'].iloc[0])}).")
        bad |= bad_dates
    df["date"] = dates

    # Numeric columns.
    for col in NUMERIC + [c for c in OPTIONAL_NUMERIC if c in df.columns]:
        raw_vals = df[col].astype(str).str.replace(r"[$,]", "", regex=True).str.strip()
        nums = pd.to_numeric(raw_vals, errors="coerce")
        non_numeric = nums.isna() & (raw_vals != "")
        if non_numeric.any():
            report.warnings.append(f"{int(non_numeric.sum())} row(s) have a '{col}' that is not a number and were excluded "
                                   f"(first at row {int(df.loc[non_numeric, '_row'].iloc[0])}).")
            bad |= non_numeric
        df[col] = nums
        negative = nums < 0
        if negative.any():
            report.warnings.append(f"{int(negative.sum())} row(s) have a negative '{col}' (impossible) and were excluded "
                                   f"(first at row {int(df.loc[negative, '_row'].iloc[0])}).")
            bad |= negative.fillna(False)

    # Impossible funnels.
    impossible = (df["clicks"] > df["impressions"]).fillna(False)
    if impossible.any():
        report.warnings.append(f"{int(impossible.sum())} row(s) have more clicks than impressions and were excluded "
                               f"(first at row {int(df.loc[impossible, '_row'].iloc[0])}).")
        bad |= impossible
    over = (df["orders"] > df["sessions"]).fillna(False)
    if over.any():
        report.warnings.append(f"{int(over.sum())} row(s) have more orders than sessions and were excluded "
                               f"(first at row {int(df.loc[over, '_row'].iloc[0])}).")
        bad |= over
    no_orders_rev = ((df["orders"] == 0) & (df["revenue"] > 0)).fillna(False)
    if no_orders_rev.any():
        report.warnings.append(f"{int(no_orders_rev.sum())} row(s) report revenue with zero orders and were excluded.")
        bad |= no_orders_rev

    # Channel names (only on rows not already bad, but merge across all for transparency).
    df["channel"], merges = canonicalize_channels(df["channel"])
    df["campaign_id"] = df["campaign_id"].astype(str).str.strip()
    if merges:
        report.channel_merges = merges
        parts = [f"'{', '.join(v)}' -> '{k}'" for k, v in merges.items()]
        report.warnings.append("Inconsistent channel names were merged: " + "; ".join(parts) + ".")

    # Duplicates (after channel normalisation): keep first, exclude repeats.
    key = ["date", "campaign_id", "channel"] + [c for c in DIMENSION_COLS if c in df.columns]
    for c in DIMENSION_COLS:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()
    dup = df.duplicated(subset=key, keep="first") & ~bad
    if dup.any():
        report.warnings.append(f"{int(dup.sum())} duplicate {'/'.join(key)} row(s) were excluded "
                               f"(first at row {int(df.loc[dup, '_row'].iloc[0])}). Duplicates are never summed automatically.")
        bad |= dup

    clean = df.loc[~bad].drop(columns="_row").reset_index(drop=True)
    for col in INTEGER_COLS:
        clean[col] = clean[col].round().astype("int64")
    report.rows_used = len(clean)
    report.rows_excluded = int(bad.sum())

    if report.rows_used == 0:
        report.errors.append("No usable rows remained after validation. Fix the issues listed above and upload the file again.")
        return None, report

    if report.rows_excluded:
        report.info.append(f"{report.rows_excluded} of {report.rows_in} rows were excluded; all KPIs use the remaining {report.rows_used}.")
    if clean["date"].dt.date.nunique() < 14:
        report.warnings.append("Fewer than 14 distinct dates: trends are not reliable with such a short window.")
    if (clean["spend"] == 0).all():
        report.info.append("All spend values are zero: metrics based on spend (ROAS, CPA) are not applicable.")
    if "new_customers" not in clean.columns:
        report.info.append("No new_customers column: cost per new customer is not calculated.")
    report.info.append(DATA_GRANULARITY_NOTE)
    return clean, report
