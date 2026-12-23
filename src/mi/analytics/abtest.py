"""Two-arm experiment analysis for a binary conversion outcome. Deterministic; no AI; no SciPy needed.

Methods and assumptions (shown in the UI):
- Each unit is counted once, in one arm, and its outcome is converted / not converted. Units are independent.
- Per-arm 95% intervals: Wilson score interval (behaves well near 0% and with small samples).
- Absolute lift (treatment rate - control rate) interval: Newcombe's hybrid score method built from the two Wilson
  intervals. It stays valid when an arm has zero conversions.
- Relative lift = absolute lift / control rate. Its interval uses the log risk ratio (Katz) and is only reported
  when both arms have at least one conversion; it is undefined when the control rate is zero.
- Test: two-sided two-proportion z-test (pooled) when every expected cell count is at least 5; otherwise Fisher's
  exact test (two-sided, summing tables no more likely than the observed one).
- Sample ratio mismatch (SRM): chi-square goodness-of-fit against the planned split, flagged when p < 0.001.
- The output never names a "winner". A p-value below alpha only says the difference is hard to explain by chance
  alone if the design assumptions hold; whether to act is a human decision that weighs size, cost and risk.
- For observational designs the same arithmetic is shown, but differences are associations, not effects.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

Z95 = 1.959963984540054


def _z(alpha: float) -> float:
    """Two-sided critical value for the supported alphas."""
    return {0.10: 1.6448536269514722, 0.05: Z95, 0.01: 2.5758293035489004}.get(round(alpha, 2), Z95)


def norm_sf(x: float) -> float:
    return 0.5 * math.erfc(x / math.sqrt(2))


def wilson_interval(conversions: int, n: int, alpha: float = 0.05) -> tuple[float | None, float | None]:
    if n <= 0:
        return None, None
    z = _z(alpha)
    p = conversions / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def newcombe_interval(c1: int, n1: int, c2: int, n2: int, alpha: float = 0.05) -> tuple[float | None, float | None]:
    """Interval for p2 - p1 (treatment minus control)."""
    if n1 <= 0 or n2 <= 0:
        return None, None
    p1, p2 = c1 / n1, c2 / n2
    l1, u1 = wilson_interval(c1, n1, alpha)
    l2, u2 = wilson_interval(c2, n2, alpha)
    d = p2 - p1
    lower = d - math.sqrt((p2 - l2) ** 2 + (u1 - p1) ** 2)
    upper = d + math.sqrt((u2 - p2) ** 2 + (p1 - l1) ** 2)
    return lower, upper


def two_proportion_z(c1: int, n1: int, c2: int, n2: int) -> tuple[float | None, float | None]:
    pooled = (c1 + c2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return None, None
    z = (c2 / n2 - c1 / n1) / se
    return z, 2 * norm_sf(abs(z))


def _log_comb(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher_exact(c1: int, n1: int, c2: int, n2: int) -> float:
    """Two-sided Fisher's exact p-value for the 2x2 table [[c1, n1-c1], [c2, n2-c2]]."""
    k_total = c1 + c2
    n_total = n1 + n2
    lo, hi = max(0, k_total - n2), min(k_total, n1)
    log_denom = _log_comb(n_total, k_total)

    def prob(k: int) -> float:
        return math.exp(_log_comb(n1, k) + _log_comb(n2, k_total - k) - log_denom)

    p_obs = prob(c1)
    total = sum(p for p in (prob(k) for k in range(lo, hi + 1)) if p <= p_obs * (1 + 1e-7))
    return min(1.0, total)


def srm_check(n1: int, n2: int, planned_control_share: float = 0.5) -> dict:
    total = n1 + n2
    e1, e2 = total * planned_control_share, total * (1 - planned_control_share)
    chi2 = (n1 - e1) ** 2 / e1 + (n2 - e2) ** 2 / e2 if e1 > 0 and e2 > 0 else 0.0
    p = math.erfc(math.sqrt(chi2 / 2))   # chi-square survival function with 1 degree of freedom
    return {"chi2": chi2, "p_value": p, "flag": p < 0.001, "planned_control_share": planned_control_share,
            "observed_control_share": n1 / total if total else None}


@dataclass
class ABResult:
    design_type: str
    alpha: float
    control_units: int
    control_conversions: int
    treatment_units: int
    treatment_conversions: int
    control_rate: float | None
    treatment_rate: float | None
    control_ci: tuple
    treatment_ci: tuple
    absolute_lift: float | None
    absolute_lift_ci: tuple
    relative_lift: float | None
    relative_lift_ci: tuple
    test: str
    statistic: float | None
    p_value: float | None
    srm: dict
    distinguishable: bool | None
    warnings: list[str] = field(default_factory=list)
    interpretation: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


ASSUMPTIONS = [
    "Each unit appears once, in one arm, and is either converted or not (binary outcome).",
    "Units are independent: one unit's outcome does not affect another's.",
    "The analysis window and primary metric were fixed before looking at results (no peeking or early stopping).",
    "Intervals are 95% unless another alpha is chosen; they describe sampling uncertainty only, not bias.",
]


def analyze_ab(control_units: int, control_conversions: int, treatment_units: int, treatment_conversions: int,
               design_type: str = "randomized_ab", alpha: float = 0.05, planned_control_share: float = 0.5,
               min_units_per_arm: int = 100) -> ABResult:
    for name, v in (("control units", control_units), ("treatment units", treatment_units),
                    ("control conversions", control_conversions), ("treatment conversions", treatment_conversions)):
        if v is None or int(v) != v or v < 0:
            raise ValueError(f"{name.capitalize()} must be a whole number of 0 or more.")
    n1, c1, n2, c2 = int(control_units), int(control_conversions), int(treatment_units), int(treatment_conversions)
    if n1 == 0 or n2 == 0:
        raise ValueError("Each arm needs at least one unit.")
    if c1 > n1 or c2 > n2:
        raise ValueError("Conversions cannot exceed units in an arm.")
    if design_type not in {"randomized_ab", "observational"}:
        raise ValueError("design_type must be 'randomized_ab' or 'observational'.")

    p1, p2 = c1 / n1, c2 / n2
    warnings: list[str] = []
    pooled = (c1 + c2) / (n1 + n2)
    expected = [n1 * pooled, n1 * (1 - pooled), n2 * pooled, n2 * (1 - pooled)]
    if min(expected) >= 5:
        test = "Two-proportion z-test (pooled, two-sided)"
        stat, p = two_proportion_z(c1, n1, c2, n2)
    else:
        test = "Fisher's exact test (two-sided), used because an expected cell count is below 5"
        stat, p = None, fisher_exact(c1, n1, c2, n2)
    abs_ci = newcombe_interval(c1, n1, c2, n2, alpha)
    rel = (p2 - p1) / p1 if p1 > 0 else None
    rel_ci: tuple = (None, None)
    if c1 > 0 and c2 > 0:
        log_rr = math.log(p2 / p1)
        se = math.sqrt(1 / c2 - 1 / n2 + 1 / c1 - 1 / n1)
        z = _z(alpha)
        rel_ci = (math.exp(log_rr - z * se) - 1, math.exp(log_rr + z * se) - 1)
    srm = srm_check(n1, n2, planned_control_share)
    if design_type == "observational":
        srm = {**srm, "flag": False, "note": "Not applicable: an observational comparison has no planned split."}

    if min(n1, n2) < min_units_per_arm:
        warnings.append(f"Small sample: at least one arm has fewer than {min_units_per_arm} units. Intervals are wide "
                        "and the result can change a lot with a few more conversions.")
    if c1 + c2 == 0:
        warnings.append("Neither arm has any conversions, so there is no information about a difference yet.")
    elif min(c1, c2) == 0:
        warnings.append("One arm has zero conversions. The relative lift is undefined or unstable; rely on the absolute "
                        "difference and its interval.")
    if c1 + c2 < 20 and c1 + c2 > 0:
        warnings.append("Fewer than 20 conversions in total: treat any difference as very preliminary.")
    if srm["flag"]:
        warnings.append(f"Sample ratio mismatch: the observed split ({srm['observed_control_share']:.1%} control) differs "
                        f"from the planned {planned_control_share:.0%} more than chance explains (p < 0.001). Check "
                        "assignment and tracking before trusting the result.")
    if design_type == "observational":
        warnings.append("Observational comparison: groups were not randomly assigned, so the difference is an "
                        "association. Self-selection or other factors may explain it.")

    distinguishable = None if p is None else (p < alpha and abs_ci[0] is not None and (abs_ci[0] > 0 or abs_ci[1] < 0))
    interp = []
    lo, hi = abs_ci
    if lo is not None:
        interp.append(f"Observed difference (treatment minus control): {(p2 - p1) * 100:+.2f} percentage points; "
                      f"{int((1 - alpha) * 100)}% interval {lo * 100:+.2f} to {hi * 100:+.2f} pp.")
    if distinguishable:
        interp.append(f"The interval excludes zero and p = {p:.4f} < {alpha}: the difference is unlikely to be chance "
                      "alone if the design assumptions hold." + (" Because the design is observational, it still "
                                                                 "does not show cause." if design_type == "observational" else ""))
    elif p is not None:
        interp.append(f"p = {p:.4f} and the interval includes zero: the data cannot distinguish the arms at alpha = {alpha}. "
                      "The evidence is inconclusive: this is not proof that the arms perform the same. Do not extend "
                      "the test just to reach significance; continue only if the planned sample size has not been "
                      "reached, otherwise record the result as inconclusive or redesign the test.")
    interp.append("No winner is declared automatically. Weigh the size of the difference, its interval, guardrail "
                  "metrics, cost and risk, then record a human decision.")
    return ABResult(design_type, alpha, n1, c1, n2, c2, p1, p2, wilson_interval(c1, n1, alpha), wilson_interval(c2, n2, alpha),
                    p2 - p1, abs_ci, rel, rel_ci, test, stat, p, srm, distinguishable, warnings, interp, list(ASSUMPTIONS))


def results_from_rows(rows) -> dict[str, dict]:
    """Group validated experiment-CSV rows into {experiment_key: {control: row, treatment: row, meta...}}."""
    out: dict[str, dict] = {}
    for r in rows.to_dict("records"):
        e = out.setdefault(r["experiment_key"], {"name": r.get("experiment_name") or r["experiment_key"],
                                                 "design_type": r.get("design_type") or "",
                                                 "unit_definition": r.get("unit_definition") or ""})
        e[r["variant"]] = r
    return out


# ---------------------------------------------------------------- planning: power and sample size
def norm_ppf(q: float) -> float:
    """Inverse standard normal CDF (Acklam's rational approximation, |error| < 1.2e-9 after one Newton step)."""
    if not 0 < q < 1:
        raise ValueError("Probability must be between 0 and 1.")
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    plow = 0.02425
    if q < plow:
        x = math.sqrt(-2 * math.log(q))
        z = (((((c[0] * x + c[1]) * x + c[2]) * x + c[3]) * x + c[4]) * x + c[5]) / ((((d[0] * x + d[1]) * x + d[2]) * x + d[3]) * x + 1)
    elif q > 1 - plow:
        x = math.sqrt(-2 * math.log(1 - q))
        z = -(((((c[0] * x + c[1]) * x + c[2]) * x + c[3]) * x + c[4]) * x + c[5]) / ((((d[0] * x + d[1]) * x + d[2]) * x + d[3]) * x + 1)
    else:
        x = q - 0.5
        r = x * x
        z = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * x / \
            (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    e = 0.5 * math.erfc(-z / math.sqrt(2)) - q
    u = e * math.sqrt(2 * math.pi) * math.exp(z * z / 2)
    return z - u / (1 + z * u / 2)


def sample_size_per_arm(baseline_rate: float, mde: float, alpha: float = 0.05, power: float = 0.8,
                        mde_type: str = "absolute", ratio: float = 1.0) -> dict:
    """Units per arm for a two-sided two-proportion z-test (control n; treatment n x ratio).

    mde is the minimum detectable effect: in percentage points as a fraction (0.01 = 1 pp) when mde_type is
    'absolute', or as a relative change (0.10 = +10%) when 'relative'.
    """
    if not 0 < baseline_rate < 1:
        raise ValueError("Baseline conversion must be between 0% and 100%.")
    if mde <= 0:
        raise ValueError("The minimum detectable effect must be positive.")
    if not 0 < alpha < 1 or not 0 < power < 1:
        raise ValueError("Alpha and power must be between 0 and 1.")
    p1 = baseline_rate
    p2 = p1 + mde if mde_type == "absolute" else p1 * (1 + mde)
    if not 0 < p2 < 1:
        raise ValueError("Baseline plus the effect must stay between 0% and 100%.")
    za, zb = norm_ppf(1 - alpha / 2), norm_ppf(power)
    pbar = (p1 + ratio * p2) / (1 + ratio)
    num = (za * math.sqrt(pbar * (1 - pbar) * (1 + 1 / ratio)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / ratio)) ** 2
    n1 = math.ceil(num / (p2 - p1) ** 2)
    return {"control_n": n1, "treatment_n": math.ceil(n1 * ratio), "total_n": n1 + math.ceil(n1 * ratio),
            "p_control": p1, "p_treatment": p2, "absolute_effect": p2 - p1, "relative_effect": (p2 - p1) / p1,
            "alpha": alpha, "power": power}


def duration_days(total_n: int, daily_eligible_units: float, share_in_test: float = 1.0) -> int | None:
    if daily_eligible_units <= 0 or share_in_test <= 0:
        return None
    return math.ceil(total_n / (daily_eligible_units * share_in_test))


def achieved_power(n1: int, n2: int, p1: float, p2: float, alpha: float = 0.05) -> float:
    """Approximate power of the two-sided z-test for true rates p1, p2 and the given sample sizes."""
    if n1 <= 0 or n2 <= 0 or p1 == p2:
        return alpha
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    za = norm_ppf(1 - alpha / 2)
    z = abs(p2 - p1) / se
    return float(norm_sf(za - z) + norm_sf(za + z))


def practical_significance(abs_lift: float, ci: tuple, practical_threshold: float) -> str:
    """Compare the interval with the smallest effect that matters to the business (absolute, as a fraction)."""
    lo, hi = ci
    if lo is None:
        return "unknown"
    if lo >= practical_threshold:
        return "The whole interval is above the practical threshold: the effect is large enough to matter."
    if hi < practical_threshold and lo > -practical_threshold:
        return "The whole interval is smaller than the practical threshold: any effect is likely too small to matter."
    if hi < -practical_threshold:
        return "The whole interval is below minus the threshold: the treatment is likely worse by a meaningful amount."
    return "The interval includes effects both above and below the practical threshold: practical importance is uncertain."
