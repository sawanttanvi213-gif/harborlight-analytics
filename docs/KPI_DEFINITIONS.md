# Marketing KPI definitions

All values are computed in `src/mi/analytics/kpis.py` over the **validated** rows in the selected date range and channels.
Any ratio whose denominator is zero or missing is `n/a` (never 0, infinity or NaN).

| KPI | Formula | Notes |
|---|---|---|
| Revenue | Σ revenue | Revenue **as attributed by the data source**. Not profit |
| Spend | Σ spend | Marketing spend in the file only |
| Orders | Σ orders | "Orders or conversions"; could be qualified inquiries |
| CTR | clicks ÷ impressions | |
| Click-to-session rate | sessions ÷ clicks | Fact only; can differ from 1 due to tracking loss |
| Conversion rate | orders ÷ sessions | Session-based, not click-based |
| AOV | revenue ÷ orders | |
| Cost per order (CPA) | spend ÷ orders | Marketing spend only. **Not** a full CAC |
| Revenue-to-spend | revenue ÷ spend | Descriptive, all channels. Not profit, not causal |
| ROAS (ads only) | revenue ÷ spend, over rows with spend > 0 **in ROAS-eligible channels** | Valid only where revenue is attributed to advertising spend. Default eligibility: channel name contains paid, ads, display, shopping, affiliate, influencer, sponsored, ppc, cpc or cpm. Editable in the dashboard. Not profit |
| Marketing cost per new customer | spend ÷ new_customers | Only shown if a `new_customers` column exists. Marketing spend only, so **not full CAC** (no salaries, tools, discounts, COGS) |
| Weekly trend | grouped by Monday-start week | First/last week may be partial; needs ≥ 14 distinct days to be called reliable |
| Revenue change, 2nd vs 1st half | (rev₂ − rev₁) ÷ rev₁ | Descriptive only; does not say why |

## What the numbers do not tell you

- **Causality.** Differences between channels or periods are associations. Audience, seasonality, promotions and tracking
  all confound them. Only a randomized experiment supports a causal claim.
- **Profit.** Without margins and non-marketing costs, ROAS and revenue-to-spend are not profitability.
- **Attribution.** This app does not re-attribute revenue. If your platform double-counts across channels, totals will too.

## Data granularity and attribution assumptions (also shown in the app)

One row per **date × campaign_id × channel**, daily totals as exported from the platform or store. Duplicate keys are
excluded, never summed. Channel spelling variants are merged and reported.

## Validation rules (`analytics/validation.py`)

Blocking errors: unreadable CSV, no data rows, missing required columns, no usable rows left.
Row-level exclusions (counted and reported with the first offending row number): blank required value, unreadable date,
non-numeric value, negative value, clicks > impressions, orders > sessions, revenue with zero orders, duplicate key.
Header aliases accepted (e.g. `visitors`/`visits` → `sessions`, `conversions` → `orders`, `cost` → `spend`).
Currency symbols and thousands separators are parsed.


## v0.3 decision metrics

| Metric | Formula | Where | Notes |
|---|---|---|---|
| Revenue per visitor | revenue ÷ visitors | Periods, Customers, Offers | |
| ROAS (paid) | revenue ÷ spend, paid channels only | Periods | Email and organic show n/a, never infinity |
| Absolute abandonment | visitors(step−1) − visitors(step) | Funnel opportunities | People lost |
| Relative abandonment | 1 − visitors(step) ÷ visitors(step−1) | Funnel opportunities | Share lost |
| Revenue per +1 pp at a step | eligible × 0.01 × downstream rates × ABV | Revenue impact, Funnel | Projection |
| Incremental contribution | Δ net revenue × margin − Δ spend | Revenue impact | Margin is an assumption |
| Break-even lift (pp) | cost ÷ (bookings per pp × ABV × margin) | Revenue impact | |
| Repeat rate | customers with ≥ 2 bookings ÷ customers (window) | Customers | |
| 12-month rebooking | rebooked within 365 days ÷ customers acquired in the quarter | Customers | Only cohorts with full follow-up |
| Blended spend per new customer | spend ÷ first-time bookings | Customers | Not channel CAC |
| Modeled iROAS | modeled incremental revenue ÷ spend (52 weeks) | MMM | Synthetic, model-dependent |
| Marginal ROAS | Δ modeled revenue from the next dollar at current spend | MMM, Optimizer | |
| WAPE | Σ\|y − ŷ\| ÷ Σ\|y\| | Forecast, MMM | Selection metric |
| Revenue drivers | LMDI split of visitors × CR × ABV | Periods, Executive | Sums exactly to the change |
| Channel CAC (v0.3.1) | channel spend ÷ new customers attributed to that channel | GrowthPilot > Customers | Attributed, not causal; n/a for owned channels |
| Session completion (v0.3.1) | sessions whose last page is Complete booking ÷ sessions | Customer Journeys | Clickstream sample |
| Median dwell (v0.3.1) | median recorded seconds on a page across page views | Customer Journeys | Long dwell can mean interest or confusion |
| Exit rate (v0.3.1) | sessions ending on a page (without completing) ÷ sessions that viewed it | Customer Journeys | Where, not why |
| Scenario spend per modeled booking (v0.3.1) | weekly spend ÷ modeled media bookings | Budget optimizer | Exploratory |
