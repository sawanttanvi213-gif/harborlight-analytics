# Data dictionary

Every file described here is **synthetic and fictional**. Harborlight Voyages is an invented cruise line used only to
demonstrate travel analytics. It is not affiliated with, and is not based on data from, any real company.

Regenerate the travel files at any time (fixed seed, so the output is identical):

```powershell
.\.venv\Scripts\python.exe -m src.mi.travel_data
```

## How the travel files fit together

All five travel files come from **one booking-level simulation** (`src/mi/travel_data.py`, seed 20240101), so they
reconcile exactly. The tests check this:

| Check | Rule |
|---|---|
| Bookings | campaign file `bookings` = journey `complete_booking` = number of cohort rows = offer file `bookings` |
| Visitors | campaign file `visitors` = journey `landing_page` = offer file `visitors` |
| Revenue | campaign file `revenue` = cohort `revenue` = offer file `revenue` (to the cent, after rounding) |
| Funnel | each journey stage is less than or equal to the stage before it |
| Eligibility | Loyalty Offer is only shown to returning customers |

Date coverage: 2024-01-01 to 2025-12-31 (731 days, including the leap day 2024-02-29). The experiment file covers
three fictional tests run in 2025.

## Travel files, field by field

### `all travel files`

| Field | Type | Description |
|---|---|---|
| `data_label` | text | Always 'synthetic_fictional'. These files are invented and are not real business results. |

### `travel_campaign_performance_synthetic.csv`

| Field | Type | Description |
|---|---|---|
| `date` | date | Calendar day (2024-01-01 to 2025-12-31; includes leap day 2024-02-29). |
| `campaign_id` | text | Fictional campaign identifier. |
| `channel` | text | Marketing channel: Paid Search, Paid Social, Display, Affiliate, Email, Organic Search. |
| `customer_type` | text | first_time or returning, at the time of the visit or booking (booking-level status). |
| `offer_type` | text | Offer shown: Early Booking, Family Package, Loyalty Offer (returning customers only), No Offer. |
| `promotion_active` | 0/1 | 1 if a planned sitewide promotion was running that day (known in advance). |
| `impressions` | integer | Ad impressions, email sends or search impressions. |
| `clicks` | integer | Clicks. Never exceeds impressions. |
| `visitors` | integer | Daily unique visitors who reached the landing page (visit-level: a person visiting on two days counts twice). |
| `bookings` | integer | Completed bookings. Equals the number of rows in the cohort file for the same keys. |
| `revenue` | number (USD) | Booking revenue net of discounts. Not profit. |
| `spend` | number (USD) | Media or programme cost. 0 for Organic Search. |
| `discount_cost` | number (USD) | Discount given on the bookings (gross value minus revenue). |
| `new_customers` | integer | Bookings by first-time customers (equal to bookings on first_time rows). |

### `travel_booking_journey_synthetic.csv`

| Field | Type | Description |
|---|---|---|
| `week_start` | date | Monday of the week. The last week of 2025 is partial (3 days). |
| `channel / customer_type / offer_type` | text | Same definitions as the campaign file. |
| `campaign_id` | text | Campaign of the session's entry (same IDs as the campaign file); added in v0.3 so the funnel can be segmented by campaign. Device type is not recorded. |
| `landing_page ... complete_booking` | integer | Visitors reaching each of the six funnel stages. Closed funnel: each stage is a subset of the previous one. |

### `travel_customer_cohorts_synthetic.csv`

| Field | Type | Description |
|---|---|---|
| `booking_id` | text | Unique booking identifier. |
| `booking_date` | date | Date the booking was completed. |
| `customer_id` | text | Fictional customer identifier (no personal data). |
| `customer_first_booking_date` | date | Date of the customer's first ever booking, from the fictional CRM (can be before 2024). |
| `customer_type` | text | Booking-level status: first_time if this booking is the customer's first ever booking. |
| `gross_booking_value / discount_amount / revenue` | number (USD) | revenue = gross_booking_value - discount_amount. |

### `travel_offer_performance_synthetic.csv`

| Field | Type | Description |
|---|---|---|
| `month` | YYYY-MM | Calendar month. |
| `visitors / bookings / revenue / discount_cost / gross_booking_value` | number | Monthly totals by offer and customer type; reconcile with the campaign file. |

### `travel_experiment_results_synthetic.csv`

| Field | Type | Description |
|---|---|---|
| `experiment_key / experiment_name` | text | Fictional experiment identifier and name. |
| `design_type` | text | randomized_ab (random assignment) or observational (no random assignment). |
| `unit_definition` | text | What one unit is and what counts as a conversion. |
| `variant` | text | control or treatment. |
| `units / conversions` | integer | Units exposed and units that converted (binary outcome). |
| `revenue` | number (USD) or blank | Revenue from converting units, when measured. |

## Session clickstream (v0.3.1, synthetic)

### `travel_clickstream_synthetic.csv` (one row per page view; 4,000 sessions in 2025)

Generated by `python -m src.mi.travel_clickstream` (seed 20250101). It is an independent sample, not a breakdown of
the weekly funnel file, so its counts do not add up to the funnel counts.

| Column | Meaning |
|---|---|
| `session_id` | Synthetic session key |
| `date` | Session date (YYYY-MM-DD) |
| `channel`, `campaign_id`, `customer_type`, `offer_type` | Session attributes; constant within a session |
| `page` | One of the six funnel stage keys (`landing_page` … `complete_booking`) |
| `event_index` | Page-view order in the session, contiguous from 1 |
| `dwell_seconds` | Recorded time on the page, in seconds (synthetic, lognormal around a stage median) |
| `data_label` | Always `synthetic_fictional` |

Validation rules: whole sessions are excluded (and counted) if an index is missing or repeated, attributes change
within a session, a page is unknown, dwell is negative, or `complete_booking` is not the last event.

## Educational MMM files (v0.3, synthetic)

These come from a separate simulation (`python -m src.mi.travel_mmm`, seed 20230102). It is used only by the
Marketing mix model and Budget optimizer tabs. It does not reconcile with the transactional travel files, by design.

### `travel_mmm_weekly_synthetic.csv` (156 rows, weeks starting 2023-01-02)

| Field | Type | Description |
|---|---|---|
| `week_start` | date | Monday of the week. |
| `spend_paid_search`, `spend_paid_social`, `spend_display`, `spend_affiliate` | number (USD) | Weekly media spend. Display runs in bursts; each channel has 6 dark weeks; spend correlations are at most 0.12 in absolute value. |
| `promo_days` | integer | Promotion days in the week (control). |
| `holiday_days` | integer | Public-holiday days in the week (control). |
| `competitor_price_index` | number | 1.0 = price parity (control; elasticity -0.8 in the simulation). |
| `bookings`, `revenue` | number | Outcome = baseline (level, 4%/yr trend, seasonality, promotions, holidays, price) + media effects (adstock, then Hill saturation) + noise; revenue = bookings × $2,650. |
| `data_label` | text | Always `synthetic_fictional`. |

### `travel_mmm_ground_truth_synthetic.csv`

| Field | Type | Description |
|---|---|---|
| `true_contrib_<channel>` | number | True weekly bookings caused by the channel in the simulation. |
| `true_baseline`, `true_media_bookings` | number | True non-media bookings and total media bookings. |

Real data never has a ground-truth file. It exists here only to measure how well the MMM recovers the answer.

## Upload formats accepted by the app

Uploads are validated before anything is saved. Missing required columns block the file; bad rows are excluded and
counted, never silently fixed.

| File type | Required columns | Optional columns |
|---|---|---|
| Booking journey (funnel) | `week_start`, `channel`, `customer_type`, `offer_type`, `landing_page`, `browse_itineraries`, `compare_cabins`, `review_offer`, `start_booking`, `complete_booking` | `data_label` |
| Customer cohort (one row per booking) | `booking_id`, `booking_date`, `customer_id`, `customer_first_booking_date`, `channel`, `offer_type`, `revenue` | `customer_type`, `campaign_id`, `data_label` |
| Offer performance (monthly) | `month`, `offer_type`, `customer_type`, `visitors`, `bookings`, `revenue` | `data_label` |
| Experiment results (control and treatment) | `experiment_key`, `variant`, `units`, `conversions` | `experiment_name`, `design_type`, `unit_definition`, `start_date`, `end_date`, `data_label` |
| Session clickstream (one row per page view) | `session_id`, `date`, `channel`, `customer_type`, `page`, `event_index`, `dwell_seconds` | `campaign_id`, `offer_type`, `data_label` |

Performance (campaign) CSVs keep the original format (see `data/performance_data_dictionary.csv` and
[KPI definitions](KPI_DEFINITIONS.md)); v0.2 adds optional `customer_type`, `offer_type`, `promotion_active` and
`discount_cost` columns and accepts `bookings` as an alias for `orders`.
