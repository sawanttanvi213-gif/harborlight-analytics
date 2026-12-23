"""Synthetic data for the FICTIONAL travel analytics case "Harborlight Voyages (fictional)".

Everything here is invented, generated from a fixed seed, and inspired only by the general shape of cruise
booking journeys. It is not based on, and does not represent, any real company's data. Every file carries a
`data_label` column with the value `synthetic_fictional`.

One booking-level simulation feeds all five files, so their counts reconcile exactly:
- campaign performance (daily)  -> bookings, revenue, visitors per date/campaign/channel/customer type/offer
- booking journey (weekly)      -> the same visitors and bookings, plus the intermediate funnel stages
- customer cohorts (per booking)-> one row per booking; row count equals total bookings
- offer performance (monthly)   -> the same visitors, bookings, revenue and discount cost, by offer
- experiment results            -> separate, self-contained A/B test summaries (not part of the funnel above)
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DATA_DIR

TRAVEL_SEED = 20240101
START = date(2024, 1, 1)   # 2024 is a leap year: Feb 29 exists, which the YoY logic must handle
END = date(2025, 12, 31)
DATA_LABEL = "synthetic_fictional"

TRAVEL_CAMPAIGN = "travel_campaign_performance_synthetic.csv"
TRAVEL_JOURNEY = "travel_booking_journey_synthetic.csv"
TRAVEL_COHORT = "travel_customer_cohorts_synthetic.csv"
TRAVEL_OFFER = "travel_offer_performance_synthetic.csv"
TRAVEL_EXPERIMENT = "travel_experiment_results_synthetic.csv"
TRAVEL_RESEARCH = "sample_research_harborlight_fictional.csv"
TRAVEL_DICT = "travel_data_dictionary.csv"
TRAVEL_FILES = {"travel_campaign_performance_synthetic.csv", "travel_booking_journey_synthetic.csv",
                "travel_customer_cohorts_synthetic.csv", "travel_offer_performance_synthetic.csv",
                "travel_experiment_results_synthetic.csv", "sample_research_harborlight_fictional.csv",
                "travel_data_dictionary.csv"}

TRAVEL_BRAND = {
    "name": "Harborlight Voyages (fictional)",
    "category": "Cruise travel analytics case",
    "offering": "A FICTIONAL cruise line used only to demonstrate travel analytics. Itineraries, offers, customers "
                "and results are synthetic.",
    "audience": "First-time cruisers and returning cruisers.",
    "positioning": "Easy-to-compare cruise holidays for first-time and returning travellers.",
    "voice": "Clear, reassuring and practical.",
    "objectives": "Understand which channels and offers are associated with higher booking conversion among "
                  "first-time and returning customers.",
    "customer_problems": "Hypotheses to test: cabin options are hard to compare; first-time cruisers are unsure what "
                         "is included in the price; families want clear total costs before starting a booking.",
    "channels": "Paid Search, Paid Social, Display, Affiliate, Email, Organic Search",
    "constraints": "No affiliation with any real cruise line.",
    "campaign_concept": "Compare cabins with confidence.",
}

STAGES = ["landing_page", "browse_itineraries", "compare_cabins", "review_offer", "start_booking", "complete_booking"]
STAGE_LABELS = {
    "landing_page": "1. Landing page", "browse_itineraries": "2. Browse itineraries",
    "compare_cabins": "3. Compare cabins", "review_offer": "4. Review offer",
    "start_booking": "5. Start booking", "complete_booking": "6. Complete booking",
}
OFFERS = ["Early Booking", "Family Package", "Loyalty Offer", "No Offer"]
CUSTOMER_TYPES = ["first_time", "returning"]
DISCOUNT_RATE = {"Early Booking": 0.10, "Family Package": 0.15, "Loyalty Offer": 0.07, "No Offer": 0.0}
GROSS_VALUE = {"Early Booking": 2500.0, "Family Package": 3600.0, "Loyalty Offer": 2800.0, "No Offer": 2300.0}

# campaign_id, channel, active months (None = all year), daily spend, organic base visitors/day, spend coefficient,
# returning-visitor share, browse-intent multiplier, offers shown, click->visit rate, CTR
_CAMPAIGNS = [
    ("PS-BRAND", "Paid Search", None, 600.0, 40.0, 0.80, 0.40, 1.15,
     ["No Offer", "Early Booking", "Family Package", "Loyalty Offer"], 0.92, 0.080),
    ("PS-GENERIC", "Paid Search", None, 900.0, 0.0, 0.60, 0.12, 0.95, ["No Offer", "Early Booking"], 0.90, 0.030),
    ("SOC-PROSPECT", "Paid Social", None, 800.0, 0.0, 0.70, 0.08, 0.80, ["No Offer", "Family Package"], 0.85, 0.010),
    ("SOC-WAVE-SEASON", "Paid Social", {1, 2, 3}, 1200.0, 0.0, 0.60, 0.15, 0.85, ["Early Booking", "No Offer"], 0.85, 0.012),
    ("DISPLAY-SUMMER", "Display", {5, 6, 7}, 700.0, 0.0, 0.50, 0.10, 0.75, ["Family Package", "No Offer"], 0.80, 0.004),
    ("AFF-PARTNERS", "Affiliate", None, 400.0, 0.0, 0.70, 0.15, 1.00, ["No Offer", "Family Package"], 0.90, 0.020),
    ("EMAIL-CRM", "Email", None, 150.0, 70.0, 0.30, 0.75, 1.10,
     ["Loyalty Offer", "Early Booking", "Family Package", "No Offer"], 0.95, 0.035),
    ("ORG-SEARCH", "Organic Search", None, 0.0, 160.0, 0.0, 0.25, 1.00, ["No Offer", "Early Booking", "Family Package"], 0.93, 0.040),
]
_OFFER_WEIGHT = {"No Offer": 0.45, "Early Booking": 0.30, "Family Package": 0.20, "Loyalty Offer": 0.35}
_CAMPAIGN_OFFER_BOOST = {("SOC-WAVE-SEASON", "Early Booking"): 2.0, ("DISPLAY-SUMMER", "Family Package"): 2.0,
                         ("EMAIL-CRM", "Loyalty Offer"): 1.6}


# ------------------------------------------------------------------ calendar
def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(year: int, month: int, weekday: int) -> date:
    d = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def us_holidays(year: int) -> dict[date, str]:
    """A small fixed set of US public holidays plus the Black Friday to Cyber Monday shopping period."""
    thanksgiving = _nth_weekday(year, 11, 3, 4)
    return {
        date(year, 1, 1): "New Year's Day",
        _last_weekday(year, 5, 0): "Memorial Day",
        date(year, 7, 4): "Independence Day",
        _nth_weekday(year, 9, 0, 1): "Labor Day",
        thanksgiving: "Thanksgiving",
        thanksgiving + timedelta(days=1): "Black Friday",
        thanksgiving + timedelta(days=4): "Cyber Monday",
        date(year, 12, 25): "Christmas Day",
    }


def promotion_active(d: date) -> bool:
    """Planned, sitewide promotion calendar (known in advance, so it is a legitimate model input)."""
    thanksgiving = _nth_weekday(d.year, 11, 3, 4)
    return (date(d.year, 1, 15) <= d <= date(d.year, 2, 15)          # wave-season sale
            or date(d.year, 6, 10) <= d <= date(d.year, 6, 16)        # summer flash sale
            or thanksgiving + timedelta(days=1) <= d <= thanksgiving + timedelta(days=4))


def _season(d: date) -> float:
    doy = d.timetuple().tm_yday
    return 1.0 + 0.25 * math.cos(2 * math.pi * (doy - 30) / 365.25) + 0.08 * math.cos(4 * math.pi * (doy - 30) / 365.25)


# ---------------------------------------------------------------- simulation
def _weekly_budget_factors(rng: np.random.Generator, n_weeks: int) -> np.ndarray:
    """Independent budget flighting per campaign, so channel spend varies for the regression module."""
    f = np.exp(rng.normal(0.0, 0.28, n_weeks)).clip(0.45, 1.9)
    dark = rng.random(n_weeks) < 0.05     # occasional paused weeks
    f[dark] = 0.0
    return f


def simulate(seed: int = TRAVEL_SEED) -> dict[str, pd.DataFrame]:
    """Run the booking simulation once and return all travel datasets (deterministic for a given seed)."""
    rng = np.random.default_rng(seed)
    n_days = (END - START).days + 1
    n_weeks = n_days // 7 + 2
    budgets = {c[0]: _weekly_budget_factors(rng, n_weeks) for c in _CAMPAIGNS}
    holidays = {**us_holidays(2024), **us_holidays(2025)}

    # Customers with a first booking before 2024 (from the fictional CRM history) can return during the window.
    legacy_n = 5200
    legacy_first = [START - timedelta(days=int(x)) for x in rng.integers(30, 5 * 365, legacy_n)]
    customers: list[tuple[str, date]] = [(f"CUST-{i + 1:06d}", d0) for i, d0 in enumerate(legacy_first)]
    customers.sort(key=lambda t: t[1])
    next_customer = legacy_n + 1
    next_booking = 1

    campaign_rows, bookings = [], []
    for day in range(n_days):
        d = START + timedelta(days=day)
        week = day // 7
        year_growth = 1.05 if d.year == 2025 else 1.0
        promo = promotion_active(d)
        hol = holidays.get(d)
        hol_factor = 1.6 if hol in {"Black Friday", "Cyber Monday"} else (0.85 if hol else 1.0)
        weekday = 1.08 if d.weekday() == 6 else (0.95 if d.weekday() == 5 else 1.0)
        traffic = _season(d) * hol_factor * weekday * year_growth * (1.15 if promo else 1.0)
        new_today: list[tuple[str, date]] = []
        eligible_returning = len(customers)   # only customers whose first booking is before today

        for (cid, channel, months, base_spend, organic, coef, ret_share, intent, offers, c2s, ctr) in _CAMPAIGNS:
            if months is not None and d.month not in months:
                continue
            spend_growth = 1.08 if (d.year == 2025 and channel == "Paid Search") else 1.0
            spend = 0.0
            if base_spend:
                spend = max(0.0, base_spend * budgets[cid][week] * spend_growth * rng.normal(1.0, 0.08))
            expected = (organic + coef * spend ** 0.75) * traffic
            visitors_total = int(rng.poisson(max(expected, 0.0)))

            # Split visitors over customer type x offer cells.
            cells, weights = [], []
            for ctype in CUSTOMER_TYPES:
                share = ret_share if ctype == "returning" else 1 - ret_share
                allowed = [o for o in offers if not (o == "Loyalty Offer" and ctype == "first_time")]
                w = np.array([_OFFER_WEIGHT[o] * _CAMPAIGN_OFFER_BOOST.get((cid, o), 1.0) for o in allowed])
                w = w / w.sum() * share
                for o, wi in zip(allowed, w):
                    cells.append((ctype, o))
                    weights.append(wi)
            weights = np.array(weights) / np.sum(weights)
            split = rng.multinomial(visitors_total, weights)

            day_rows = []
            for (ctype, offer), v in zip(cells, split):
                v = int(v)
                ret = ctype == "returning"
                p_browse = min(0.95, 0.62 * intent * (1.08 if ret else 1.0))
                p_compare = 0.48
                p_review = 0.55 * (1.18 if ret else 0.80) * (0.93 if (d.year == 2025 and not ret) else 1.0)
                p_start = 0.50 * {"Early Booking": 1.10, "Family Package": 1.05, "Loyalty Offer": 1.15, "No Offer": 1.0}[offer]
                p_complete = 0.30 * (1.35 if ret else 0.85) * (1.20 if promo else 1.0)
                browse = int(rng.binomial(v, p_browse)) if v else 0
                compare = int(rng.binomial(browse, p_compare)) if browse else 0
                review = int(rng.binomial(compare, min(p_review, 0.95))) if compare else 0
                start = int(rng.binomial(review, min(p_start, 0.95))) if review else 0
                complete = int(rng.binomial(start, min(p_complete, 0.95))) if start else 0
                day_rows.append({"ctype": ctype, "offer": offer, "visitors": v, "browse": browse, "compare": compare,
                                 "review": review, "start": start, "complete": complete})

            day_rows = [r for r in day_rows if r["visitors"] > 0]
            if not day_rows:
                if spend <= 0:
                    continue
                day_rows = [{"ctype": "first_time", "offer": "No Offer", "visitors": 0, "browse": 0, "compare": 0,
                             "review": 0, "start": 0, "complete": 0}]

            # Allocate spend in cents proportionally to visitors; the largest row takes the rounding remainder.
            cents = int(round(spend * 100))
            tot_v = sum(r["visitors"] for r in day_rows)
            alloc = [int(cents * r["visitors"] / tot_v) if tot_v else 0 for r in day_rows]
            alloc[int(np.argmax([r["visitors"] for r in day_rows]))] += cents - sum(alloc)

            for r, c in zip(day_rows, alloc):
                revenue = gross_sum = disc_sum = 0.0
                for _ in range(r["complete"]):
                    if r["ctype"] == "first_time":
                        cust = (f"CUST-{next_customer:06d}", d)
                        next_customer += 1
                        new_today.append(cust)
                        customer_id, first = cust
                    else:
                        customer_id, first = customers[int(rng.integers(0, eligible_returning))]
                    gross = GROSS_VALUE[r["offer"]] * (1.08 if r["ctype"] == "returning" else 1.0) * float(rng.lognormal(0, 0.25))
                    gross = round(gross, 2)
                    disc = round(gross * DISCOUNT_RATE[r["offer"]], 2)
                    net = round(gross - disc, 2)
                    revenue += net
                    gross_sum += gross
                    disc_sum += disc
                    bookings.append({
                        "booking_id": f"BKG-{next_booking:07d}", "booking_date": d.isoformat(), "customer_id": customer_id,
                        "customer_first_booking_date": first.isoformat(), "customer_type": r["ctype"], "channel": channel,
                        "campaign_id": cid, "offer_type": r["offer"], "gross_booking_value": gross,
                        "discount_amount": disc, "revenue": net, "data_label": DATA_LABEL})
                    next_booking += 1
                clicks = int(round(r["visitors"] / c2s))
                impressions = int(round(clicks / ctr)) if clicks else 0
                campaign_rows.append({
                    "date": d.isoformat(), "campaign_id": cid, "channel": channel, "customer_type": r["ctype"],
                    "offer_type": r["offer"], "promotion_active": int(promo), "impressions": impressions,
                    "clicks": clicks, "visitors": r["visitors"], "bookings": r["complete"],
                    "revenue": round(revenue, 2), "spend": round(c / 100, 2), "discount_cost": round(disc_sum, 2),
                    "gross_booking_value": round(gross_sum, 2),
                    "new_customers": r["complete"] if r["ctype"] == "first_time" else 0,
                    "_browse": r["browse"], "_compare": r["compare"], "_review": r["review"], "_start": r["start"],
                    "data_label": DATA_LABEL})
        customers.extend(new_today)

    camp = pd.DataFrame(campaign_rows)
    journey = _journey_from(camp)
    offers = _offers_from(camp)
    camp_out = camp.drop(columns=["_browse", "_compare", "_review", "_start", "gross_booking_value"])
    return {
        TRAVEL_CAMPAIGN: camp_out,
        TRAVEL_JOURNEY: journey,
        TRAVEL_COHORT: pd.DataFrame(bookings),
        TRAVEL_OFFER: offers,
        TRAVEL_EXPERIMENT: _experiments(np.random.default_rng(seed + 7)),
    }


def _journey_from(camp: pd.DataFrame) -> pd.DataFrame:
    d = camp.copy()
    dt = pd.to_datetime(d["date"])
    d["week_start"] = (dt - pd.to_timedelta(dt.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d")
    g = d.groupby(["week_start", "channel", "campaign_id", "customer_type", "offer_type"], as_index=False)[
        ["visitors", "_browse", "_compare", "_review", "_start", "bookings"]].sum()
    g.columns = ["week_start", "channel", "campaign_id", "customer_type", "offer_type", *STAGES]
    g = g[g["landing_page"] > 0].reset_index(drop=True)
    g["data_label"] = DATA_LABEL
    return g


def _offers_from(camp: pd.DataFrame) -> pd.DataFrame:
    d = camp.copy()
    d["month"] = d["date"].str[:7]
    g = d.groupby(["month", "offer_type", "customer_type"], as_index=False)[
        ["visitors", "bookings", "gross_booking_value", "discount_cost", "revenue"]].sum()
    for c in ["gross_booking_value", "discount_cost", "revenue"]:
        g[c] = g[c].round(2)
    g["data_label"] = DATA_LABEL
    return g


def _experiments(rng: np.random.Generator) -> pd.DataFrame:
    """Three fictional experiment summaries, chosen to exercise different statistical situations."""
    specs = [
        # key, name, design, unit, start, end, [(variant, units, true_rate, abv)]
        ("EXP-CABIN-COMPARE", "Cabin comparison table redesign", "randomized_ab",
         "Visitors who reached Compare cabins; conversion = started a booking", "2025-09-01", "2025-09-28",
         [("control", 6120, 0.230, 0.0), ("treatment", 6085, 0.252, 0.0)]),
        ("EXP-LOYALTY-EMAIL", "Loyalty offer email (members who opened vs did not open)", "observational",
         "Returning customers emailed; conversion = completed booking within 14 days", "2025-03-03", "2025-03-30",
         [("control", 4300, 0.021, 2900.0), ("treatment", 2150, 0.034, 2900.0)]),
        ("EXP-FAMILY-BANNER", "Family Package banner on itinerary page (pilot)", "randomized_ab",
         "Visitors to family itineraries; conversion = completed booking", "2025-11-03", "2025-11-09",
         [("control", 182, 0.0, 0.0), ("treatment", 176, 0.02, 0.0)]),
    ]
    rows = []
    for key, name, design, unit, start, end, arms in specs:
        for variant, units, rate, abv in arms:
            conv = int(rng.binomial(units, rate)) if rate > 0 else 0
            revenue = round(float(sum(abv * rng.lognormal(0, 0.2) for _ in range(conv))), 2) if abv else ""
            rows.append({"experiment_key": key, "experiment_name": name, "design_type": design, "unit_definition": unit,
                         "start_date": start, "end_date": end, "variant": variant, "units": units,
                         "conversions": conv, "revenue": revenue, "data_label": DATA_LABEL})
    return pd.DataFrame(rows)


# ------------------------------------------------------------- research rows
HARBORLIGHT_RESEARCH = [
    ("survey", "first cruise", "I have never cruised before and I could not tell which cabin type was worth the extra money."),
    ("survey", "family trip", "With two kids I need the total price including taxes and fees before I even start a booking."),
    ("interview_note", "first cruise", "Participant opened four tabs to compare cabins side by side because the site showed one at a time."),
    ("survey", "returning", "We cruise every year, so I go straight to the deals page and look for my loyalty discount."),
    ("review", "family trip", "The family package was good value once I understood that kids' fares were included."),
    ("survey", "first cruise", "I worried about what was included. Are drinks extra? Wi-Fi? I did not want surprises."),
    ("interview_note", "returning", "Returning cruiser said the booking flow is fine but the offer terms are buried in small print."),
    ("survey", "early booking", "Booking early only makes sense if I can change dates later. The rules were not clear."),
    ("survey", "first cruise", "The itinerary pages were lovely but I could not find the cabin size or the view."),
    ("review", "returning", "Booked on my phone in five minutes because my details were saved from last time."),
    ("survey", "family trip", "I gave up when the price jumped after choosing the cabin. It felt like a bait and switch."),
    ("interview_note", "first cruise", "Participant asked whether an inside cabin would feel claustrophobic; no photos answered it."),
    ("survey", "early booking", "The early booking discount was the reason I decided this year instead of next."),
    ("survey", "returning", "I want my loyalty tier to show on the offer page so I know the price is really mine."),
    ("review", "first cruise", "Live chat helped me compare balcony and ocean view cabins. Without it I would have left."),
    ("survey", "family trip", "Connecting cabins for a family should be a filter, not something I have to call about."),
    ("interview_note", "early booking", "Participant compared the same sailing on two travel sites before returning to book direct."),
    ("survey", "first cruise", "Reviews from other first-time cruisers would reassure me more than the brochure photos."),
    ("survey", "returning", "Email offers are useful when they match the ports I like. Generic ones I ignore."),
    ("review", "family trip", "The booking form asked for every passenger's passport details before showing the final price."),
    ("survey", "first cruise", "I read about deposit and cancellation rules three times and still was not sure."),
    ("survey", "early booking", "A countdown on the offer made me feel rushed rather than excited."),
]


def research_df() -> pd.DataFrame:
    return pd.DataFrame(HARBORLIGHT_RESEARCH, columns=["source", "occasion", "text"])[["source", "text", "occasion"]]


# ------------------------------------------------------------ data dictionary
TRAVEL_DICTIONARY = [
    # file, field, type, description
    ("all travel files", "data_label", "text", "Always 'synthetic_fictional'. These files are invented and are not real business results."),
    (TRAVEL_CAMPAIGN, "date", "date", "Calendar day (2024-01-01 to 2025-12-31; includes leap day 2024-02-29)."),
    (TRAVEL_CAMPAIGN, "campaign_id", "text", "Fictional campaign identifier."),
    (TRAVEL_CAMPAIGN, "channel", "text", "Marketing channel: Paid Search, Paid Social, Display, Affiliate, Email, Organic Search."),
    (TRAVEL_CAMPAIGN, "customer_type", "text", "first_time or returning, at the time of the visit or booking (booking-level status)."),
    (TRAVEL_CAMPAIGN, "offer_type", "text", "Offer shown: Early Booking, Family Package, Loyalty Offer (returning customers only), No Offer."),
    (TRAVEL_CAMPAIGN, "promotion_active", "0/1", "1 if a planned sitewide promotion was running that day (known in advance)."),
    (TRAVEL_CAMPAIGN, "impressions", "integer", "Ad impressions, email sends or search impressions."),
    (TRAVEL_CAMPAIGN, "clicks", "integer", "Clicks. Never exceeds impressions."),
    (TRAVEL_CAMPAIGN, "visitors", "integer", "Daily unique visitors who reached the landing page (visit-level: a person visiting on two days counts twice)."),
    (TRAVEL_CAMPAIGN, "bookings", "integer", "Completed bookings. Equals the number of rows in the cohort file for the same keys."),
    (TRAVEL_CAMPAIGN, "revenue", "number (USD)", "Booking revenue net of discounts. Not profit."),
    (TRAVEL_CAMPAIGN, "spend", "number (USD)", "Media or programme cost. 0 for Organic Search."),
    (TRAVEL_CAMPAIGN, "discount_cost", "number (USD)", "Discount given on the bookings (gross value minus revenue)."),
    (TRAVEL_CAMPAIGN, "new_customers", "integer", "Bookings by first-time customers (equal to bookings on first_time rows)."),
    (TRAVEL_JOURNEY, "week_start", "date", "Monday of the week. The last week of 2025 is partial (3 days)."),
    (TRAVEL_JOURNEY, "channel / customer_type / offer_type", "text", "Same definitions as the campaign file."),
    (TRAVEL_JOURNEY, "campaign_id", "text", "Campaign of the session's entry (same IDs as the campaign file). Lets the funnel be segmented by campaign. Device type is not recorded."),
    (TRAVEL_JOURNEY, "landing_page ... complete_booking", "integer", "Visitors reaching each of the six funnel stages. Closed funnel: each stage is a subset of the previous one."),
    (TRAVEL_COHORT, "booking_id", "text", "Unique booking identifier."),
    (TRAVEL_COHORT, "booking_date", "date", "Date the booking was completed."),
    (TRAVEL_COHORT, "customer_id", "text", "Fictional customer identifier (no personal data)."),
    (TRAVEL_COHORT, "customer_first_booking_date", "date", "Date of the customer's first ever booking, from the fictional CRM (can be before 2024)."),
    (TRAVEL_COHORT, "customer_type", "text", "Booking-level status: first_time if this booking is the customer's first ever booking."),
    (TRAVEL_COHORT, "gross_booking_value / discount_amount / revenue", "number (USD)", "revenue = gross_booking_value - discount_amount."),
    (TRAVEL_OFFER, "month", "YYYY-MM", "Calendar month."),
    (TRAVEL_OFFER, "visitors / bookings / revenue / discount_cost / gross_booking_value", "number", "Monthly totals by offer and customer type; reconcile with the campaign file."),
    ("travel_mmm_weekly_synthetic.csv", "week_start", "date", "Monday of each week, 2023-01-02 to 2025-12-22 (156 weeks). Separate simulation used only by the educational MMM."),
    ("travel_mmm_weekly_synthetic.csv", "spend_paid_search / spend_paid_social / spend_display / spend_affiliate", "number (USD)", "Weekly media spend by channel. Display runs in bursts; each channel has dark weeks so effects can be separated."),
    ("travel_mmm_weekly_synthetic.csv", "promo_days / holiday_days / competitor_price_index", "number", "Controls: promotion days in the week, public-holiday days, competitor price index (1.0 = parity)."),
    ("travel_mmm_weekly_synthetic.csv", "bookings / revenue", "number", "Weekly outcome generated from known adstock, saturation and baseline parameters plus noise."),
    ("travel_mmm_ground_truth_synthetic.csv", "true_contrib_<channel> / true_baseline / true_media_bookings", "number", "The simulation's true weekly contributions. Exists only because the data is simulated; used to test how well the MMM recovers the answer."),
    (TRAVEL_EXPERIMENT, "experiment_key / experiment_name", "text", "Fictional experiment identifier and name."),
    (TRAVEL_EXPERIMENT, "design_type", "text", "randomized_ab (random assignment) or observational (no random assignment)."),
    (TRAVEL_EXPERIMENT, "unit_definition", "text", "What one unit is and what counts as a conversion."),
    (TRAVEL_EXPERIMENT, "variant", "text", "control or treatment."),
    (TRAVEL_EXPERIMENT, "units / conversions", "integer", "Units exposed and units that converted (binary outcome)."),
    (TRAVEL_EXPERIMENT, "revenue", "number (USD) or blank", "Revenue from converting units, when measured."),
]


def build_travel_files(seed: int = TRAVEL_SEED) -> dict[str, pd.DataFrame]:
    files = simulate(seed)
    files[TRAVEL_RESEARCH] = research_df()
    files[TRAVEL_DICT] = pd.DataFrame(TRAVEL_DICTIONARY, columns=["file", "field", "type", "description"])
    return files


def write_travel_files(directory: Path | str = DATA_DIR) -> list[Path]:
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, df in build_travel_files().items():
        p = out / name
        df.to_csv(p, index=False)
        paths.append(p)
    return paths


def read_travel(name: str, directory: Path | str = DATA_DIR) -> str:
    path = Path(directory) / name
    if not path.exists():
        write_travel_files(directory)
    return path.read_text(encoding="utf-8")


if __name__ == "__main__":  # python -m src.mi.travel_data
    for p in write_travel_files():
        print("wrote", p)
