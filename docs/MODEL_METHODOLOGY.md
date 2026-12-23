# Model methodology (v0.3)

Every number below was produced by the code in this repository on the bundled **synthetic, fictional** data
(Harborlight Voyages). Rerun anything with the commands at the end. None of these results describe a real business.

## 1. Revenue impact simulator (`src/mi/analytics/scenarios.py`)

**Baseline (observed).** For the selected window (default 2025-01-01 to 2025-12-31):

- Funnel volumes come from the weekly journey file, split by customer type.
- Net revenue per booking, discount cost and spend come from the daily campaign file.

The journey file's weeks and the campaign file's calendar days differ at the window edges. Revenue is therefore
scaled to the funnel's bookings (`revenue × journey_bookings / campaign_bookings`), so the booking value is
unchanged. `scripts/verify_numbers.py` checks this.

**Levers (assumptions):**

| Lever | Unit | Applied to |
|---|---|---|
| Step conversion | percentage points (pp) | visitors who reached the previous step (its eligible population) |
| Overall conversion | pp of landing visitors | all landing visitors (cannot be combined with step levers) |
| Returning-customer conversion | pp on every step | returning customers only |
| Ad spend | % | traffic, scaled by the MMM response curve when its quality gate passed, else no traffic change |
| Average booking value | % | all bookings |
| Discount depth | pp of gross value | discounted bookings only (observed share of bookings using an offer) |
| Booking response to discount | % bookings per +1 pp | an explicit assumption, default 0 |
| Contribution margin | share of net revenue | an assumption; no cost of goods is in the data |

**No double counting.** Levers are applied one after another, in a fixed order:

1. spend
2. steps
3. overall
4. returning
5. discount
6. booking value

Each waterfall bar is the change from the previous state, so the bars add up to the total exactly (tested).

**Formulas:**

- bookings = Σ over customer types of visitors × Π(step rates)
- net revenue = bookings × ABV − Δ discount cost
- contribution = net revenue × margin − spend
- break-even pp = cost ÷ (bookings per +1 pp × ABV × margin)

**Results** (2025, 30% margin, all projections):

| Scenario | Result |
|---|---|
| +1 pp booking completion | +208.7 bookings and +$552,230 net revenue (= 1% of the 20,868 visitors who started a booking × $2,646.30) |
| Same lift, contribution | +$165,669 |
| Break-even for a $50,000 initiative | +0.30 pp |
| Conservative, expected, optimistic | 0.5×, 1×, 1.5× the levers: +104 / +209 / +313 bookings |

## 2. Weekly forecasting (`src/mi/analytics/forecasting.py`)

**Target:** weekly bookings, revenue or conversion rate, from the campaign file (105 weeks).

**Models:**

- **Seasonal naive.** Same week last year (lag 52).
- **Ridge regression.** Standardized features.
- **Gradient boosting.** Shallow trees.

**Features:**

- planned spend by channel
- promotion and holiday days
- trend
- Fourier seasonality (k = 1, 2)
- lagged target (1 and 2 weeks)
- last week's customer and offer mix

No same-week outcome is ever a feature.

**Evaluation:**

- **Split.** Train, then 12 validation weeks, then 12 test weeks. The split is strictly chronological.
- **Hyperparameters.** Chosen with 4-fold expanding-window time-series CV inside the training weeks.
- **Model selection.** Uses validation WAPE only. Gradient boosting must beat ridge by at least 0.5 WAPE points, and nothing replaces the naive rule unless it beats it.
- **Test weeks.** Used once, for the final report.

**Prediction intervals:**

- They come from the 10th and 90th percentiles of out-of-sample residuals (rolling folds plus validation weeks).
- They widen by √h for horizon h.
- Real coverage on the test weeks is reported, not assumed.

**Results:**

| Target | Selected | Test WAPE | Seasonal-naive WAPE | Gradient boosting WAPE | 80% interval coverage (test) |
|---|---|---|---|---|---|
| Bookings | Ridge | 7.7% | 14.1% | 11.6% | 83% |
| Revenue | Ridge | 7.9% | 14.0% | 11.6% | 83% |
| Conversion rate | Gradient boosting (won on validation) | 7.9% | 8.5% | — (ridge 7.7%) | 75% |

For conversion rate, gradient boosting won on validation, while ridge was slightly better on test (7.7% vs 7.9%). This is shown honestly in the app.

**Next four weeks (bookings, spend at the recent average, no promotions):**

| Week starting | Forecast | 80% range |
|---|---|---|
| 2025-12-29 | 158 | 142–176 |
| 2026-01-05 | 163 | 140–188 |
| 2026-01-12 | 166 | 137–197 |
| 2026-01-19 | 167 | 134–203 |

**Importance:**

- Ridge: standardized coefficients.
- Gradient boosting: permutation importance on validation weeks.

Both describe what the model uses, not causes.

## 3. Educational marketing mix model (`src/mi/travel_mmm.py`, `src/mi/analytics/mmm.py`)

**Label everywhere:** "Educational MMM prototype (synthetic data)".

**Why a separate dataset.** Two years of transactional data gives too few weeks to separate carryover, saturation,
seasonality and trend. A separate 156-week synthetic series (2023-01-02 onward) is therefore generated from **known**
parameters (`TRUE_PARAMS`, seed 20230102). This makes recovery testable.

The series is designed for identification:

- Display runs in bursts.
- Each channel has 6 dark weeks.
- Spend correlations satisfy |r| ≤ 0.12.

**Model:**

- adstock: aₜ = (xₜ + θ·aₜ₋₁) · (1 − θ), normalized so the steady state equals spend
- saturation: Hill(a; K, s) = aˢ / (aˢ + Kˢ)
- bookingsₜ = intercept + Σ_c β_c · Hill(adstock(spend_c)) + controls + εₜ
- controls: trend, two Fourier pairs, promotion days, holiday week, log competitor price index

**Estimation:**

- Ridge with non-negative media coefficients, solved as a bounded least-squares (scipy `nnls`) on an augmented system.
- Media columns are standardized before the penalty. The intercept and controls are unpenalized and free in sign.
- θ, K and s are chosen per channel by coordinate grid search, minimizing 3-fold × 13-week time-series CV RMSE on the first 130 weeks only.
- The last 26 weeks are a holdout.

**Results (selected settings):**

- Holdout WAPE 3.4% vs 7.8% for the seasonal-naive rule.
- Holdout R² 0.86.
- Durbin-Watson 1.86.
- Every VIF ≤ 1.2.
- Quality gate: passed.

| Channel | Spend (52 wk) | Observed last-touch ROAS* | Modeled iROAS | 90% bootstrap range | Marginal ROAS | True iROAS (simulation) |
|---|---|---|---|---|---|---|
| Paid Search | $591,471 | 11.01 | 5.45 | 4.85–6.07 | 4.03 | 6.82 |
| Paid Social | $383,373 | 5.74 | 6.48 | 4.86–8.19 | 3.07 | 5.17 |
| Display | $46,685 | 3.51 | 4.93 | 2.00–8.16 | 1.98 | 5.84 |
| Affiliate | $146,202 | 9.06 | 15.99 | 10.87–19.74 | 6.75 | 7.16 |

\* Observed ROAS comes from the separate transactional campaign file. It is shown to contrast the concept, not to reconcile the two datasets.

**Honest finding.** Affiliate is overstated about 2× and the bootstrap range misses the truth. The bootstrap holds the
transforms fixed, so it understates uncertainty from transform selection. Two checks:

- With the **true** transforms fixed, the total modeled media contribution is within 8% of the truth (2,967 vs 2,759 bookings in the last 52 weeks).
- Per-channel errors stay within 50%. Paid Social is overstated (7.47 vs 5.17).

The lesson the app shows: MMM estimates need calibration against lift tests before budget moves.

**Four ROAS concepts, kept separate:**

| Concept | Definition | Caveat |
|---|---|---|
| Observed (last-touch) ROAS | credited revenue ÷ spend | Includes sales that would have happened anyway |
| Modeled iROAS | modeled incremental revenue ÷ spend | Average return, conditional on model assumptions |
| Marginal ROAS | revenue from the next dollar at current spend | What matters for reallocation |
| Causal incrementality | needs randomized or quasi-experimental identification | Not claimed anywhere |

**Quality gate (optimization is disabled if any check fails):**

- holdout WAPE below naive
- holdout R² ≥ 0.5
- no zero media coefficient
- media VIF ≤ 10

## 4. Budget optimizer (`src/mi/analytics/optimizer.py`)

**Method:**

- Local search from the current allocation. It moves money pairwise from the channel with the lowest marginal value to the highest, halving the step, within bounds and locks.
- A greedy fill was rejected: on S-shaped curves it cut Paid Search to $0 and lost 12.5 bookings a week.
- **Objectives:** bookings, revenue, or contribution. Contribution can leave money unspent when marginal contribution turns negative.
- **Default bounds** are 0 to the largest weekly spend observed (no extrapolation).
- **Warnings** fire when a proposal exceeds the observed maximum or has under 10% historical support.
- **Sensitivity** re-optimizes with every curve scaled by 0.8, 1.0 and 1.2.

**Result at the current weekly budget of $23,813 (bookings objective):**

| Channel | Current $/wk | Proposed $/wk | Marginal ROAS now → proposed |
|---|---|---|---|
| Paid Search | 10,207 | 10,653 | 4.03 → 3.83 |
| Paid Social | 8,876 | 7,537 | 3.07 → 3.86 |
| Display | 1,737 | 919 | 1.98 → 3.75 |
| Affiliate | 2,993 | 4,705 | 6.75 → 3.84 |

- Modeled gain: +1.36 bookings and +$3,611 per week.
- Warning shown: Affiliate's proposed level was reached in under 10% of historical weeks.
- Because Affiliate is the channel the MMM overstates, the app recommends a holdout test before acting.

## 5. Period comparison and drivers (`src/mi/analytics/periods.py`)

**Modes:**

- YoY: same calendar days, leap day handled.
- MoM: full months map to full prior months, with a length note.
- WoW: −7 days.
- Custom.

**Notes the app adds:** partial periods, missing dates and unequal lengths.

**Units:** rates are compared in pp, amounts in %. ROAS covers paid channels only.

**Drivers.** Revenue = visitors × conversion × ABV, split with the additive LMDI (log-mean Divisia) method. The parts sum to the change exactly. Segment decompositions also reconcile exactly.

**Result, 2025 vs 2024:**

- Revenue +4.68% (+$815,641).
- Of that change: traffic +$1,217,414, conversion −$426,720, booking value +$24,947.
- Conversion −0.06 pp.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m src.mi.travel_data      # transactional synthetic files
.\.venv\Scripts\python.exe -m src.mi.travel_mmm       # 156-week MMM series + ground truth
.\.venv\Scripts\python.exe scripts\verify_numbers.py  # independent recomputation of headline numbers
.\.venv\Scripts\python.exe -m pytest tests\test_v03_analytics.py -q
```
