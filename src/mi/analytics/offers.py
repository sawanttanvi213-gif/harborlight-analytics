"""Offer performance comparison. Descriptive only; no AI.

Offers are not randomly assigned: they are shown to different audiences, in different channels and seasons. A higher
conversion rate for one offer is therefore an association. The checks below flag the most common reasons the raw
comparison misleads (unequal samples, different customer mix, eligibility rules). A causal answer needs a
randomized test of the offer itself.
"""

from __future__ import annotations

import pandas as pd

from .abtest import wilson_interval
from .kpis import safe_div


def offer_table(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    has_disc = "discount_cost" in df.columns and df["discount_cost"].notna().any()
    has_gross = "gross_booking_value" in df.columns and df["gross_booking_value"].notna().any()
    for offer, g in df.groupby("offer_type"):
        v, b, rev = float(g["visitors"].sum()), float(g["bookings"].sum()), float(g["revenue"].sum())
        lo, hi = wilson_interval(int(b), int(v)) if v else (None, None)
        disc = float(g["discount_cost"].sum()) if has_disc else None
        gross = float(g["gross_booking_value"].sum()) if has_gross else None
        ret_v = float(g.loc[g["customer_type"] == "returning", "visitors"].sum()) if "customer_type" in g else None
        rows.append({
            "offer_type": offer, "visitors": v, "bookings": b, "conversion_rate": safe_div(b, v), "cr_low": lo, "cr_high": hi,
            "revenue": rev, "avg_booking_value": safe_div(rev, b), "revenue_per_visitor": safe_div(rev, v),
            "gross_revenue": gross if gross is not None else (rev + disc if disc is not None else None),
            "discount_cost": disc,
            "discount_per_booking": safe_div(disc, b) if disc is not None else None,
            "discount_pct_of_gross": safe_div(disc, gross) if (disc is not None and gross) else None,
            "returning_share_of_visitors": safe_div(ret_v, v) if ret_v is not None else None,
        })
    return pd.DataFrame(rows).sort_values("visitors", ascending=False).reset_index(drop=True) if rows else pd.DataFrame()


def offer_by_customer_type(df: pd.DataFrame) -> pd.DataFrame:
    """Offers compared within the same customer type (a simple control for audience mix)."""
    rows = []
    for (offer, ctype), g in df.groupby(["offer_type", "customer_type"]):
        v, b = float(g["visitors"].sum()), float(g["bookings"].sum())
        rows.append({"offer_type": offer, "customer_type": ctype, "visitors": v, "bookings": b,
                     "conversion_rate": safe_div(b, v), "avg_booking_value": safe_div(float(g["revenue"].sum()), b)})
    return pd.DataFrame(rows)


def comparability_warnings(table: pd.DataFrame, by_type: pd.DataFrame | None = None, size_ratio: float = 5.0,
                           min_visitors: int = 1000, min_bookings: int = 30, mix_gap_pp: float = 15.0) -> list[str]:
    warns: list[str] = []
    if table.empty:
        return warns
    big, small = table["visitors"].max(), table["visitors"].min()
    if small > 0 and big / small >= size_ratio:
        warns.append(f"Sample sizes differ substantially: the largest offer audience is {big / small:.1f} times the smallest. "
                     "Rates for small offers are less precise (see the interval columns).")
    for _, r in table.iterrows():
        if r["visitors"] < min_visitors or r["bookings"] < min_bookings:
            warns.append(f"{r['offer_type']}: only {r['visitors']:,.0f} visitors and {r['bookings']:,.0f} bookings in this "
                         "selection. Treat its rates as unreliable.")
    if "returning_share_of_visitors" in table and table["returning_share_of_visitors"].notna().all():
        total_ret = safe_div((table["returning_share_of_visitors"] * table["visitors"]).sum(), table["visitors"].sum())
        for _, r in table.iterrows():
            share = r["returning_share_of_visitors"]
            if share is not None and total_ret is not None and abs(share - total_ret) * 100 >= mix_gap_pp:
                warns.append(f"{r['offer_type']}: returning customers are {share:.0%} of its visitors versus {total_ret:.0%} "
                             "overall. Audiences are not comparable; compare within customer type below.")
    if by_type is not None and not by_type.empty:
        only_ret = [o for o, g in by_type.groupby("offer_type")
                    if set(g.loc[g["visitors"] > 0, "customer_type"]) == {"returning"}]
        for o in only_ret:
            warns.append(f"{o} is only shown to returning customers (eligibility rule), so it cannot be compared with "
                         "offers shown to first-time visitors.")
    return warns


def eligibility(df: pd.DataFrame) -> pd.DataFrame:
    """Which customer types actually saw each offer (with visitors), inferred from the data."""
    rows = []
    for offer, g in df.groupby("offer_type"):
        seen = sorted(set(g.loc[g["visitors"] > 0, "customer_type"]))
        rows.append({"offer_type": offer, "shown_to": ", ".join(seen),
                     "eligible_population": "returning customers only" if seen == ["returning"] else
                     ("first-time customers only" if seen == ["first_time"] else "all customers")})
    return pd.DataFrame(rows)


def fair_comparison(df: pd.DataFrame, customer_type: str = "returning", reference: str = "No Offer") -> pd.DataFrame:
    """Each offer vs the no-offer reference inside one customer type (the eligible population).

    Uses the Newcombe interval for the difference in conversion. Still observational: within a customer type, offers
    differ by channel, season and campaign, so the difference is an association, not the offer's causal effect.
    """
    from .abtest import newcombe_interval
    d = df[df["customer_type"] == customer_type]
    ref = d[d["offer_type"] == reference]
    if ref.empty:
        return pd.DataFrame()
    rv, rb = int(ref["visitors"].sum()), int(ref["bookings"].sum())
    rows = []
    for offer, g in d.groupby("offer_type"):
        v, b, rev = int(g["visitors"].sum()), int(g["bookings"].sum()), float(g["revenue"].sum())
        diff = safe_div(b, v) - safe_div(rb, rv) if v and rv else None
        lo, hi = newcombe_interval(rb, rv, b, v) if v and rv and offer != reference else (None, None)
        rows.append({"offer_type": offer, "customer_type": customer_type, "visitors": v, "bookings": b,
                     "conversion_rate": safe_div(b, v), "difference_vs_no_offer_pp": None if diff is None else diff * 100,
                     "diff_low_pp": None if lo is None else lo * 100, "diff_high_pp": None if hi is None else hi * 100,
                     "revenue_per_visitor": safe_div(rev, v), "avg_booking_value": safe_div(rev, b)})
    return pd.DataFrame(rows).sort_values("offer_type").reset_index(drop=True)


SELECTION_NOTE = ("Selection bias: customers who receive an offer differ from those who do not (eligibility, channel, "
                  "timing and intent). Comparing within the eligible population removes one difference, not all.")

CAUSAL_NOTE = ("Descriptive comparison only. Offers were not randomly assigned, so differences in conversion or "
               "booking value are associations. They can reflect who saw the offer, when and where, rather than the "
               "offer itself. To estimate an offer's effect, run a randomized test.")
