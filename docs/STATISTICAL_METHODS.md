# Statistical methods

All code is in `src/mi/analytics/`. No statistics are computed by the AI.

## Experiment lifecycle (Experiment Library)

### 1. Plan (tab "Design and sample size")

Each plan records:

- the business problem and hypothesis
- the control and treatment
- the primary metric and guardrail metrics
- the baseline rate and the minimum detectable effect (MDE, absolute pp or relative %)
- alpha, power, required sample per arm, eligible units per day, expected duration
- a pre-registered stopping rule and a practical-significance threshold

**Sample size per arm** (two-sided two-proportion z-test, allocation ratio r = n₂/n₁):

```
p̄ = (p₁ + r·p₂) / (1 + r)
n₁ = [ z₁₋α/₂ · √(p̄(1−p̄)(1 + 1/r)) + z₁₋β · √(p₁(1−p₁) + p₂(1−p₂)/r) ]² / (p₂ − p₁)²
```

- z values come from an inverse-normal implementation (Acklam's approximation plus one Newton step, error < 1e-9).
- Check: 10% → 12% at α = 0.05 and 80% power needs 3,841 per arm, the textbook value (tested).
- **Duration** = ⌈total units ÷ eligible units per day⌉, rounded up to whole weeks in the stopping rule.
- **Example (demo plan EXP-CABIN-COMPARE):** 23% → 25% needs **7,157 per arm**. At 440 eligible visitors a day that is 33 days, or 5 full weeks.

### 2. Analyse (tab "Results and decisions")

| Quantity | Method |
|---|---|
| Per-arm conversion interval | Wilson score |
| Absolute lift interval | Newcombe hybrid score (method 10) |
| Relative lift interval | log risk ratio |
| Test | two-proportion z-test when every expected cell is ≥ 5, otherwise Fisher's exact test |
| Sample ratio mismatch (randomized only) | chi-square against the planned split |
| Achieved power | power of the z-test for the planned effect at the observed sample sizes |
| Practical significance | interval compared with the pre-registered practical threshold |

**Wording rules (enforced in code and tested):**

- No winner is declared automatically.
- If the interval includes zero, the result is described as inconclusive, which is not proof of no effect.
- The app never recommends extending a test just to reach significance. Continuing is appropriate only if the planned sample has not been reached. The app warns about peeking when it has not.

**Demo result: EXP-CABIN-COMPARE (synthetic):**

- Control 1,411/6,120 (23.06%); treatment 1,493/6,085 (24.54%).
- Difference +1.48 pp, 95% interval −0.03 to +2.99 pp, p = 0.055. SRM p = 0.75.
- Only 86% of the planned sample per arm was reached.
- Achieved power for the planned +2 pp effect: 73%.
- Correct reading: inconclusive and under-sampled. Continue to the pre-registered sample, then decide. Do not stop early or ship on this read.

### 3. Decide

The decisions available are:

- roll out
- do not roll out
- continue to the planned sample size
- redesign and rerun
- record as inconclusive
- not decided yet

Rules:

- Every decision except "not decided" requires a written reason.
- Every change is appended to `experiment_decision_log`, the audit trail. Earlier entries are never overwritten.
- Decisions saved by v0.2 (adopt / keep / extend / stop) stay readable but cannot be chosen again.

## Offers (observational)

- Offers are compared with No Offer **within the eligible population**: the Loyalty Offer is only shown to returning customers, so it is compared only with returning customers who got No Offer.
- The difference uses the Newcombe interval.
- **Result (2025, returning customers):** Loyalty Offer conversion is +0.77 pp vs No Offer (95% interval +0.35 to +1.20).
- This is an association, not incrementality. Selection bias (who is eligible, when, through which channel) remains.
- Warnings fire for unequal sample sizes (≥ 5×), small cells (< 1,000 visitors or < 30 bookings) and customer-mix gaps ≥ 15 pp.

## Funnel

Two measures are reported for each step:

- **Absolute abandonment**: people lost at the step.
- **Relative abandonment**: share of the previous stage lost.

They point to different steps in 2025:

- Most people are lost from Landing to Browse (100,056).
- The highest rate is Start booking to Complete (67.6%).

The revenue opportunity per +1 pp combines both (see MODEL_METHODOLOGY section 1). The causes of abandonment are listed as hypotheses to test, never as findings.

## Customers

| Metric | Definition | 2025 result |
|---|---|---|
| Repeat rate | customers with ≥ 2 bookings in the window ÷ customers | 16.9% |
| Cohort retention | share of customers acquired in a quarter who rebook within 365 days, only for quarters with a full year of follow-up (no right-censoring) | 2024 Q1 cohort: 38.4% |
| Blended spend per new customer | total spend ÷ first-time bookings | — |

Blended spend per new customer is labelled blended. It is not a channel CAC, because spend cannot be causally split by customer type.

## Periods

- Changes in rates are percentage points: (rate₁ − rate₀) × 100.
- Changes in amounts are percent.
- Revenue drivers use additive LMDI:
  Δ_factor = L(R₁, R₀) · ln(f₁/f₀), with L(a, b) = (a − b) / (ln a − ln b).
  The three effects sum exactly to R₁ − R₀.

## Forecast and MMM error metrics

| Metric | Formula |
|---|---|
| MAE | mean of \|y − ŷ\| |
| RMSE | √mean of (y − ŷ)² |
| WAPE | Σ\|y − ŷ\| ÷ Σ\|y\| |

WAPE is used for model selection because it is scale-free and stable when single weeks are small.
