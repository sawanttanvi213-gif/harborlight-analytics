"""First-time vs returning customer analysis. Deterministic; no AI.

Classification (customer level, one class per customer per analysis window, so nobody is double-counted):
- first-time: the customer's first ever booking (customer_first_booking_date, from the CRM) falls INSIDE the window.
- returning:  the customer's first ever booking happened BEFORE the window starts.
All of a customer's bookings and revenue in the window go to that customer's single class. A first-time customer
who books again inside the same window stays first-time for that window.

Conversion rate needs visitors as a denominator, which the booking file does not have. It is shown only when a
campaign-performance file with a customer_type column supplies visitors for the same window and filters. That rate
is booking-level (bookings recorded with that customer_type / visitors with that customer_type), and it is labelled
as such because booking-level and customer-level counts can differ.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from .kpis import safe_div

CLASS_LABELS = {"first_time": "First-time customers", "returning": "Returning customers"}


def classify_customers(bookings: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Bookings inside the window with a `customer_class` column (one class per customer)."""
    d = bookings[(bookings["booking_date"].dt.date >= start) & (bookings["booking_date"].dt.date <= end)].copy()
    first = d.groupby("customer_id")["customer_first_booking_date"].min()
    cls = (first.dt.date >= start).map({True: "first_time", False: "returning"})
    d["customer_class"] = d["customer_id"].map(cls)
    return d


def visitor_denominators(campaign: pd.DataFrame, start: date, end: date) -> dict[str, tuple[float, float]] | None:
    """{customer_type: (visitors, bookings)} from a campaign frame with customer_type, or None if unavailable."""
    if campaign is None or "customer_type" not in campaign.columns:
        return None
    d = campaign[(campaign["date"].dt.date >= start) & (campaign["date"].dt.date <= end)]
    d = d[d["customer_type"].isin(["first_time", "returning"])]
    if d.empty:
        return None
    g = d.groupby("customer_type")[["visitors", "conversions"]].sum()
    return {k: (float(v["visitors"]), float(v["conversions"])) for k, v in g.iterrows()}


def cohort_summary(bookings: pd.DataFrame, start: date, end: date,
                   denominators: dict[str, tuple[float, float]] | None = None) -> tuple[pd.DataFrame, dict]:
    """Returns (table, checks). checks proves the classes partition customers, bookings and revenue exactly."""
    d = classify_customers(bookings, start, end)
    total_rev = float(d["revenue"].sum())
    rows = []
    for cls in ["first_time", "returning"]:
        g = d[d["customer_class"] == cls]
        customers = int(g["customer_id"].nunique())
        n = int(len(g))
        rev = float(g["revenue"].sum())
        row = {"customer_class": cls, "label": CLASS_LABELS[cls], "customers": customers, "bookings": n,
               "revenue": rev, "avg_booking_value": safe_div(rev, n), "bookings_per_customer": safe_div(n, customers),
               "revenue_share": safe_div(rev, total_rev), "visitors": None, "conversion_rate": None}
        if denominators and cls in denominators:
            v, b = denominators[cls]
            row["visitors"] = v
            row["conversion_rate"] = safe_div(b, v)
            row["revenue_per_visitor"] = safe_div(rev, v)
        rows.append(row)
    table = pd.DataFrame(rows)
    checks = {
        "unique_customers": int(d["customer_id"].nunique()),
        "customers_sum": int(table["customers"].sum()),
        "bookings_total": int(len(d)),
        "bookings_sum": int(table["bookings"].sum()),
        "revenue_total": round(total_rev, 2),
        "revenue_sum": round(float(table["revenue"].sum()), 2),
    }
    checks["no_double_counting"] = (checks["unique_customers"] == checks["customers_sum"]
                                    and checks["bookings_total"] == checks["bookings_sum"]
                                    and abs(checks["revenue_total"] - checks["revenue_sum"]) < 0.01)
    if "customer_type" in d.columns:
        checks["repeat_bookings_by_first_time_customers"] = int(
            ((d["customer_class"] == "first_time") & (d["customer_type"] == "returning")).sum())
    return table, checks


def cohort_by(bookings: pd.DataFrame, start: date, end: date, column: str) -> pd.DataFrame:
    """Customers, bookings and revenue per class and dimension value (e.g. channel of the booking).

    A customer with bookings in two channels appears once in each channel row; the per-channel customer counts
    therefore do not add up to the total, and the table says so.
    """
    d = classify_customers(bookings, start, end)
    if d.empty:
        return pd.DataFrame(columns=[column, "customer_class", "customers", "bookings", "revenue", "avg_booking_value"])
    g = d.groupby([column, "customer_class"]).agg(customers=("customer_id", "nunique"), bookings=("booking_id", "count"),
                                                  revenue=("revenue", "sum")).reset_index()
    g["avg_booking_value"] = [safe_div(r, b) for r, b in zip(g["revenue"], g["bookings"])]
    return g


def repeat_rate(bookings: pd.DataFrame, start: date, end: date) -> dict:
    """Share of customers with two or more bookings inside the window (needs customer IDs)."""
    d = bookings[(bookings["booking_date"].dt.date >= start) & (bookings["booking_date"].dt.date <= end)]
    if d.empty or "customer_id" not in d:
        return {"customers": 0, "repeat_customers": 0, "repeat_rate": None}
    n = d.groupby("customer_id").size()
    return {"customers": int(len(n)), "repeat_customers": int((n >= 2).sum()), "repeat_rate": safe_div(int((n >= 2).sum()), len(n))}


def cohort_retention(bookings: pd.DataFrame, follow_days: int = 365) -> pd.DataFrame:
    """For customers whose first ever booking falls in the data, share who booked again within follow_days.

    Only acquisition quarters with a full follow-up window inside the data are reported (no right-censoring bias).
    """
    d = bookings.copy()
    data_end = d["booking_date"].max()
    data_start = d["booking_date"].min()
    first = d[d["customer_first_booking_date"] >= data_start].groupby("customer_id")["customer_first_booking_date"].min()
    if first.empty:
        return pd.DataFrame(columns=["cohort", "customers", "rebooked", "retention_rate"])
    later = d.merge(first.rename("first").reset_index(), on="customer_id")
    later = later[(later["booking_date"] > later["first"]) & (later["booking_date"] <= later["first"] + pd.Timedelta(days=follow_days))]
    rebooked = set(later["customer_id"])
    rows = []
    for q, ids in first.groupby(first.dt.to_period("Q")):
        q_end = q.end_time.normalize()
        if q_end + pd.Timedelta(days=follow_days) > data_end:
            continue
        n = len(ids)
        r = sum(1 for c in ids.index if c in rebooked)
        rows.append({"cohort": str(q), "customers": n, "rebooked": r, "retention_rate": safe_div(r, n)})
    return pd.DataFrame(rows)


def acquisition_cost(campaign: pd.DataFrame, start: date, end: date) -> dict:
    """Blended cost per new customer: all paid spend / first-time bookings in the window.

    Blended, not channel-attributed: spend in the data is not split by customer type in a way that supports a
    causal cost per acquisition, so only the overall ratio is reported.
    """
    w = campaign[(campaign["date"].dt.date >= start) & (campaign["date"].dt.date <= end)]
    if "new_customers" not in w:
        return {"blended_cost_per_new_customer": None, "note": "No new-customer column in this data."}
    new = float(w["new_customers"].sum())
    spend = float(w["spend"].sum())
    return {"blended_cost_per_new_customer": safe_div(spend, new), "spend": spend, "new_customers": new,
            "note": "Blended: total marketing spend divided by first-time bookings. Not a channel-level or causal CAC."}


def acquisition_cost_by(campaign: pd.DataFrame, start: date, end: date, by: str = "channel") -> pd.DataFrame:
    """Spend per new customer by channel (or another column), using the new customers each row records.

    New customers are as attributed in the source data (last touch), so this is a descriptive
    cost per attributed new customer, not the causal cost of acquiring one. Owned channels with no spend show n/a.
    """
    w = campaign[(campaign["date"].dt.date >= start) & (campaign["date"].dt.date <= end)]
    if "new_customers" not in w or w.empty:
        return pd.DataFrame(columns=[by, "spend", "new_customers", "cac", "share_of_new_customers"])
    g = w.groupby(by).agg(spend=("spend", "sum"), new_customers=("new_customers", "sum"),
                          bookings=("conversions", "sum")).reset_index()
    g["cac"] = [s / n if s > 0 and n > 0 else None for s, n in zip(g["spend"], g["new_customers"])]
    tot = g["new_customers"].sum()
    g["share_of_new_customers"] = g["new_customers"] / tot if tot else None
    return g.sort_values("new_customers", ascending=False).reset_index(drop=True)
