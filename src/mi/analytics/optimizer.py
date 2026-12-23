"""Budget allocation simulator on top of the MMM response curves.

Greedy marginal allocation: spend is added in small steps to the channel with the highest modeled marginal return,
within per-channel minimum and maximum bounds, until the budget is used (or, for the contribution objective, until no
channel returns more than it costs). With concave response curves this matches the optimum of the modeled problem.

The result is a modeled scenario, not a forecast of what will happen. It is only as good as the response curves,
which come from an educational MMM on synthetic data. Optimization is refused when the model fails its quality gate.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..travel_mmm import CHANNEL_LABELS
from .mmm import MMMResult

OBJECTIVES = {
    "bookings": "Maximize modeled bookings",
    "revenue": "Maximize modeled revenue",
    "contribution": "Maximize estimated contribution (needs a margin assumption)",
}


@dataclass
class Allocation:
    table: pd.DataFrame
    objective: str
    budget: float
    current_total: float
    totals: dict
    warnings: list[str] = field(default_factory=list)
    unspent: float = 0.0


def default_bounds(res: MMMResult) -> dict[str, tuple[float, float]]:
    """Default range: zero to the largest weekly spend actually observed (no extrapolation by default)."""
    return {c: (0.0, res.observed_range(c)[1]) for c in res.channels}


def _value(res: MMMResult, c: str, spend: float, objective: str, margin: float) -> float:
    b = float(res.response(c, spend))
    if objective == "bookings":
        return b
    rev = b * res.avg_booking_value
    if objective == "revenue":
        return rev
    return rev * margin - spend


def optimize(res: MMMResult, budget: float, bounds: dict[str, tuple[float, float]] | None = None,
             locked: dict[str, float] | None = None, objective: str = "bookings", margin: float | None = None,
             steps: int = 600) -> Allocation:
    if not res.gate.get("passed"):
        raise ValueError("Optimization is disabled: the model failed its quality checks (" +
                         "; ".join(res.gate.get("issues", [])) + ").")
    if objective not in OBJECTIVES:
        raise ValueError(f"Unknown objective: {objective}")
    if objective == "contribution":
        if margin is None or not 0 < margin < 1:
            raise ValueError("The contribution objective needs a contribution margin between 0 and 1 (an assumption).")
    margin = margin or 0.0
    if budget <= 0:
        raise ValueError("Enter a positive weekly budget.")
    bounds = {**default_bounds(res), **(bounds or {})}
    locked = locked or {}
    lo = {c: (locked[c] if c in locked else bounds[c][0]) for c in res.channels}
    hi = {c: (locked[c] if c in locked else bounds[c][1]) for c in res.channels}
    for c in res.channels:
        if lo[c] > hi[c]:
            raise ValueError(f"{CHANNEL_LABELS.get(c, c)}: minimum is above maximum.")
    if sum(lo.values()) > budget + 1e-6:
        raise ValueError("The minimums and locked budgets add up to more than the total budget.")
    current = {c: res.current_spend(c) for c in res.channels}
    # Start from today's mix scaled to the budget (inside bounds), then move money between channels in shrinking
    # steps while the modeled objective improves. Starting from the current plan keeps the proposal close to
    # historical support and handles S-shaped curves, where a greedy build-up from zero gets stuck.
    free = [c for c in res.channels if c not in locked]
    alloc = {c: float(np.clip(current[c], lo[c], hi[c])) for c in res.channels}
    pool = "__unallocated__"
    alloc[pool] = 0.0

    def val(c: str, x: float) -> float:
        return 0.0 if c == pool else _value(res, c, x, objective, margin)

    def rebalance_to_budget() -> float:
        gap = budget - sum(v for k, v in alloc.items() if k != pool)
        for _ in range(len(free) + 1):
            if abs(gap) < 1e-6:
                break
            room = {c: (hi[c] - alloc[c]) if gap > 0 else (alloc[c] - lo[c]) for c in free}
            total = sum(max(r, 0) for r in room.values())
            if total <= 1e-9:
                break
            for c in free:
                share = max(room[c], 0) / total
                alloc[c] += gap * share
            gap = budget - sum(v for k, v in alloc.items() if k != pool)
        return gap

    left = rebalance_to_budget()
    if left > 1e-6:
        alloc[pool] = left            # bounds too tight to place everything
    step = max(budget / 20, 1.0)
    movers = free + ([pool] if objective == "contribution" else [])
    while step >= max(budget / steps, 0.5):
        improved = True
        while improved:
            improved = False
            best = None
            for a in movers:                       # take from a ...
                da = min(step, alloc[a] - (0.0 if a == pool else lo[a]))
                if da <= 1e-9:
                    continue
                loss = val(a, alloc[a]) - val(a, alloc[a] - da)
                for b in movers:                   # ... give to b
                    if b == a:
                        continue
                    room = float("inf") if b == pool else hi[b] - alloc[b]
                    d = min(da, room)
                    if d <= 1e-9:
                        continue
                    gain = val(b, alloc[b] + d) - val(b, alloc[b]) - (loss if d == da else val(a, alloc[a]) - val(a, alloc[a] - d))
                    if gain > 1e-9 and (best is None or gain > best[0]):
                        best = (gain, a, b, d)
            if best:
                _, a, b, d = best
                alloc[a] -= d
                alloc[b] += d
                improved = True
        step /= 2
    remaining = alloc.pop(pool)

    rows = []
    for c in res.channels:
        cb, pb = float(res.response(c, current[c])), float(res.response(c, alloc[c]))
        rows.append({"channel": CHANNEL_LABELS.get(c, c), "key": c, "current_spend": current[c],
                     "proposed_spend": alloc[c], "change": alloc[c] - current[c],
                     "current_bookings": cb, "proposed_bookings": pb,
                     "marginal_roas_current": res.marginal_bookings_per_dollar(c, current[c]) * res.avg_booking_value,
                     "marginal_roas_proposed": res.marginal_bookings_per_dollar(c, alloc[c]) * res.avg_booking_value,
                     "observed_max": res.observed_range(c)[1],
                     "weeks_at_or_above": float(np.mean(res.spend_k[c] * 1000 >= alloc[c] - 1e-6)),
                     "locked": c in locked})
    t = pd.DataFrame(rows)
    warnings = []
    for _, r in t.iterrows():
        if r["proposed_spend"] > r["observed_max"] * 1.0001:
            warnings.append(f"{r['channel']}: proposed spend is above the highest weekly spend ever observed "
                            f"(extrapolation; the response curve is not supported by data there).")
        elif r["proposed_spend"] > 0 and r["weeks_at_or_above"] < 0.1:
            warnings.append(f"{r['channel']}: fewer than 10% of historical weeks reached this spend level; treat the "
                            f"modeled response as uncertain.")
    cur_b, new_b = t["current_bookings"].sum(), t["proposed_bookings"].sum()
    abv = res.avg_booking_value
    totals = {"current_spend": float(t["current_spend"].sum()), "proposed_spend": float(t["proposed_spend"].sum()),
              "current_media_bookings": float(cur_b), "proposed_media_bookings": float(new_b),
              "incremental_bookings": float(new_b - cur_b), "incremental_revenue": float((new_b - cur_b) * abv),
              "current_cost_per_booking": float(t["current_spend"].sum() / cur_b) if cur_b else None,
              "proposed_cost_per_booking": float(t["proposed_spend"].sum() / new_b) if new_b else None}
    if objective == "contribution":
        totals["incremental_contribution"] = float((new_b - cur_b) * abv * margin
                                                   - (t["proposed_spend"].sum() - t["current_spend"].sum()))
    return Allocation(table=t, objective=objective, budget=budget, current_total=float(t["current_spend"].sum()),
                      totals=totals, warnings=warnings, unspent=max(0.0, remaining))


def sensitivity(res: MMMResult, budget: float, objective: str = "bookings", factors=(0.8, 1.0, 1.2),
                margin: float | None = None) -> pd.DataFrame:
    """How the proposal changes if every channel's response is over- or under-estimated (scaled curves)."""
    rows = []
    for f in factors:
        scaled = _scaled(res, f)
        a = optimize(scaled, budget, objective=objective, margin=margin)
        rows.append({"response_scale": f, **{f"spend_{r['key']}": r["proposed_spend"] for _, r in a.table.iterrows()},
                     "incremental_bookings": a.totals["incremental_bookings"]})
    return pd.DataFrame(rows)


def _scaled(res: MMMResult, factor: float) -> MMMResult:
    import copy
    r = copy.copy(res)
    r.fit = copy.copy(res.fit)
    r.fit.media_coef = {c: v * factor for c, v in res.fit.media_coef.items()}
    return r


def compare_scenarios(res: MMMResult, scenarios: dict[str, dict[str, float]], margin: float | None = None) -> pd.DataFrame:
    """Modeled weekly outcome of named spend plans. Exploratory: values come from the synthetic MMM's curves, not
    from measured incremental impact. Flags plans that go beyond the highest weekly spend ever observed."""
    abv = res.avg_booking_value
    rows = []
    for name, plan in scenarios.items():
        spend = {c: max(0.0, float(plan.get(c, 0.0))) for c in res.channels}
        bookings = sum(float(res.response(c, spend[c])) for c in res.channels)
        total = sum(spend.values())
        beyond = [CHANNEL_LABELS.get(c, c) for c in res.channels if spend[c] > res.observed_range(c)[1] + 1e-6]
        row = {"scenario": name, "weekly_spend": total, "modeled_media_bookings": bookings,
               "modeled_media_revenue": bookings * abv, "cost_per_modeled_booking": total / bookings if bookings else None,
               "beyond_observed_spend": ", ".join(beyond) or "none"}
        if margin is not None:
            row["modeled_contribution"] = bookings * abv * margin - total
        rows.append(row)
    out = pd.DataFrame(rows)
    if len(out):
        base = out.iloc[0]
        out["bookings_vs_first"] = out["modeled_media_bookings"] - base["modeled_media_bookings"]
    return out
