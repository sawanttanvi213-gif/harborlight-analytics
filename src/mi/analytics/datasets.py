"""Validation for the analytics dataset kinds added in v0.2 (journey, cohort, offer, experiment, brand metrics).

Same policy as the campaign-performance validator: structural problems block; row-level problems exclude the
offending rows and are reported with counts. Nothing is silently fixed or imputed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .validation import ValidationReport, _norm_col, read_csv_text


@dataclass
class DatasetSpec:
    kind: str
    label: str
    required: list[str]
    numeric: list[str] = field(default_factory=list)       # must be >= 0
    integer: list[str] = field(default_factory=list)       # subset of numeric, rounded to int
    dates: list[str] = field(default_factory=list)
    key: list[str] = field(default_factory=list)            # duplicate check
    optional: list[str] = field(default_factory=list)
    optional_numeric: list[str] = field(default_factory=list)
    allowed: dict[str, set[str]] = field(default_factory=dict)  # categorical columns with allowed values
    month_cols: list[str] = field(default_factory=list)     # YYYY-MM
    yes_no: list[str] = field(default_factory=list)          # yes/no/1/0/true/false -> 0/1
    aliases: dict[str, list[str]] = field(default_factory=dict)


JOURNEY_STAGES = ["landing_page", "browse_itineraries", "compare_cabins", "review_offer", "start_booking", "complete_booking"]
CUSTOMER_TYPES = {"first_time", "returning"}

SPECS: dict[str, DatasetSpec] = {
    "journey": DatasetSpec(
        kind="journey", label="Booking journey (funnel)",
        required=["week_start", "channel", "customer_type", "offer_type", *JOURNEY_STAGES],
        numeric=JOURNEY_STAGES, integer=JOURNEY_STAGES, dates=["week_start"],
        key=["week_start", "channel", "customer_type", "offer_type"], optional=["campaign_id", "device_type", "data_label"],
        allowed={"customer_type": CUSTOMER_TYPES}),
    "cohort": DatasetSpec(
        kind="cohort", label="Customer cohort (one row per booking)",
        required=["booking_id", "booking_date", "customer_id", "customer_first_booking_date", "channel", "offer_type", "revenue"],
        numeric=["revenue"], dates=["booking_date", "customer_first_booking_date"], key=["booking_id"],
        optional=["customer_type", "campaign_id", "data_label"], optional_numeric=["gross_booking_value", "discount_amount"]),
    "offer": DatasetSpec(
        kind="offer", label="Offer performance (monthly)",
        required=["month", "offer_type", "customer_type", "visitors", "bookings", "revenue"],
        numeric=["visitors", "bookings", "revenue"], integer=["visitors", "bookings"], month_cols=["month"],
        key=["month", "offer_type", "customer_type"], optional=["data_label"],
        optional_numeric=["discount_cost", "gross_booking_value"], allowed={"customer_type": CUSTOMER_TYPES}),
    "experiment": DatasetSpec(
        kind="experiment", label="Experiment results (control and treatment)",
        required=["experiment_key", "variant", "units", "conversions"],
        numeric=["units", "conversions"], integer=["units", "conversions"], key=["experiment_key", "variant"],
        optional=["experiment_name", "design_type", "unit_definition", "start_date", "end_date", "data_label"],
        optional_numeric=["revenue"], allowed={"variant": {"control", "treatment"}},
        aliases={"units": ["units", "visitors", "users", "sample_size"], "conversions": ["conversions", "converted", "successes"]}),
}

_YES = {"yes", "y", "1", "true", "t"}
_NO = {"no", "n", "0", "false", "f", ""}


def _first(df: pd.DataFrame, mask: pd.Series, col: str = "_row") -> int:
    return int(df.loc[mask, col].iloc[0])


def validate_dataset(kind: str, text: str) -> tuple[pd.DataFrame | None, ValidationReport]:
    spec = SPECS[kind]
    report = ValidationReport()
    try:
        raw = read_csv_text(text)
    except Exception as exc:
        report.errors.append(f"The file could not be read as CSV ({type(exc).__name__}). Export it again as UTF-8 CSV.")
        return None, report
    if raw.empty:
        report.errors.append("The file has a header but no data rows.")
        return None, report
    rename = {}
    normalized = {_norm_col(c): c for c in raw.columns}
    for canon, options in spec.aliases.items():
        for opt in options:
            if opt in normalized:
                rename[normalized[opt]] = canon
                break
    df = raw.rename(columns=rename)
    df.columns = [_norm_col(c) for c in df.columns]
    report.rows_in = len(df)
    missing = [c for c in spec.required if c not in df.columns]
    if missing:
        report.errors.append(f"This does not look like a {spec.label} file. Missing required column(s): "
                             + ", ".join(missing) + ". See the data dictionary for the expected headers.")
        return None, report
    present_opt = [c for c in spec.optional + spec.optional_numeric if c in df.columns]
    report.optional_columns_present = present_opt
    df = df[spec.required + present_opt].copy()
    for c in df.columns:
        df[c] = df[c].astype(str).str.strip()
    df["_row"] = range(2, len(df) + 2)
    bad = pd.Series(False, index=df.index)

    for col in spec.required:
        if col in spec.yes_no:
            continue
        blank = df[col] == ""
        if blank.any():
            report.warnings.append(f"{int(blank.sum())} row(s) have a blank '{col}' and were excluded (first at row {_first(df, blank)}).")
            bad |= blank
    for col in spec.dates:
        parsed = pd.to_datetime(df[col], errors="coerce", format="mixed")
        b = parsed.isna() & (df[col] != "")
        if b.any():
            report.warnings.append(f"{int(b.sum())} row(s) have an unreadable '{col}' and were excluded (first at row {_first(df, b)}).")
            bad |= b
        df[col] = parsed
    for col in spec.month_cols:
        parsed = pd.to_datetime(df[col] + "-01", errors="coerce", format="%Y-%m-%d")
        b = parsed.isna() & (df[col] != "")
        if b.any():
            report.warnings.append(f"{int(b.sum())} row(s) have a '{col}' that is not YYYY-MM and were excluded (first at row {_first(df, b)}).")
            bad |= b
        df[col] = parsed
    for col in spec.numeric + [c for c in spec.optional_numeric if c in df.columns]:
        vals = df[col].str.replace(r"[$,]", "", regex=True)
        nums = pd.to_numeric(vals, errors="coerce")
        required = col in spec.numeric
        non_num = nums.isna() & (vals != "")
        if non_num.any():
            if required:
                report.warnings.append(f"{int(non_num.sum())} row(s) have a '{col}' that is not a number and were excluded "
                                       f"(first at row {_first(df, non_num)}).")
                bad |= non_num
            else:
                report.warnings.append(f"{int(non_num.sum())} row(s) have a non-numeric optional '{col}'; it is treated as missing for those rows.")
        neg = (nums < 0).fillna(False)
        if neg.any():
            report.warnings.append(f"{int(neg.sum())} row(s) have a negative '{col}' (impossible) and were excluded "
                                   f"(first at row {_first(df, neg)}).")
            bad |= neg
        df[col] = nums
    for col in spec.yes_no:
        low = df[col].str.lower()
        unknown = ~low.isin(_YES | _NO)
        if unknown.any():
            report.warnings.append(f"{int(unknown.sum())} row(s) have a '{col}' that is not yes/no and were excluded "
                                   f"(first at row {_first(df, unknown)}).")
            bad |= unknown
        df[col] = low.isin(_YES).astype(int)
    for col, allowed in spec.allowed.items():
        low = df[col].str.lower()
        b = ~low.isin(allowed) & (df[col] != "")
        if b.any():
            report.warnings.append(f"{int(b.sum())} row(s) have a '{col}' outside {sorted(allowed)} and were excluded "
                                   f"(first at row {_first(df, b)}).")
            bad |= b
        df[col] = low

    _kind_checks(kind, df, bad, report)

    key = list(spec.key) + [c for c in ("campaign_id", "device_type") if spec.kind == "journey" and c in df.columns]
    if key:
        dup = df.duplicated(subset=key, keep="first") & ~bad
        if dup.any():
            report.warnings.append(f"{int(dup.sum())} duplicate row(s) on {', '.join(key)} were excluded "
                                   f"(first at row {_first(df, dup)}). Duplicates are never summed automatically.")
            bad |= dup

    clean = df.loc[~bad].drop(columns="_row").reset_index(drop=True)
    for col in spec.integer:
        clean[col] = clean[col].round().astype("int64")
    report.rows_used = len(clean)
    report.rows_excluded = int(bad.sum())
    if report.rows_used == 0:
        report.errors.append("No usable rows remained after validation. Fix the issues listed above and upload again.")
        return None, report
    if report.rows_excluded:
        report.info.append(f"{report.rows_excluded} of {report.rows_in} rows were excluded; results use the remaining {report.rows_used}.")
    if "data_label" in clean.columns and (clean["data_label"].str.lower() == "synthetic_fictional").all():
        report.info.append("Every row is labelled synthetic_fictional: these are invented demonstration data, not real results.")
    return clean, report


def _kind_checks(kind: str, df: pd.DataFrame, bad: pd.Series, report: ValidationReport) -> None:
    """Rules specific to one dataset kind. Mutates `bad` in place."""
    if kind == "journey":
        for a, b in zip(JOURNEY_STAGES, JOURNEY_STAGES[1:]):
            inc = (df[b] > df[a]).fillna(False) & ~bad
            if inc.any():
                report.warnings.append(f"{int(inc.sum())} row(s) have more '{b}' than '{a}' (a closed funnel cannot grow) "
                                       f"and were excluded (first at row {_first(df, inc)}).")
                bad |= inc
    elif kind == "cohort":
        later = (df["customer_first_booking_date"] > df["booking_date"]).fillna(False) & ~bad
        if later.any():
            report.warnings.append(f"{int(later.sum())} booking(s) are dated before the customer's first booking date "
                                   f"(impossible) and were excluded (first at row {_first(df, later)}).")
            bad |= later
    elif kind in {"offer"}:
        over = (df["bookings"] > df["visitors"]).fillna(False) & ~bad
        if over.any():
            report.warnings.append(f"{int(over.sum())} row(s) have more bookings than visitors and were excluded "
                                   f"(first at row {_first(df, over)}).")
            bad |= over
    elif kind == "experiment":
        over = (df["conversions"] > df["units"]).fillna(False) & ~bad
        if over.any():
            report.warnings.append(f"{int(over.sum())} row(s) have more conversions than units and were excluded "
                                   f"(first at row {_first(df, over)}).")
            bad |= over
