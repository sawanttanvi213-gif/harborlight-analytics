"""Revenue impact simulator: projected outcomes from explicit, user-chosen assumptions on an observed baseline.

How double counting is prevented
- Levers are applied once, in a fixed order, to one funnel model split by customer type:
  traffic (ad spend) -> funnel step conversion -> returning-customer conversion -> booking value -> discount level.
- Each later lever acts on the result of the earlier ones, so effects never overlap. The waterfall shows each
  lever's sequential increment; the increments sum exactly to the total change. Order matters and is shown.
- "Overall conversion +x pp" and the step-level funnel levers describe the same thing in two ways, so they cannot
  be combined.

Units: *_pp parameters are percentage points (2.5% -> 3.5% is +1 pp); *_pct parameters are percent changes.
Every output is a projection under assumptions, never an observed result.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .datasets import JOURNEY_STAGES
from .funnel import STAGE_LABELS

STEP_KEYS = JOURNEY_STAGES[1:]          # step k: entrants = stage k-1, converters = stage k


@dataclass
class Baseline:
    window: tuple
    stages: dict[str, dict[str, float]]       # customer_type -> stage -> count
    revenue: float
    gross: float | None
    discount_cost: float | None
    discounted_bookings_share: float | None
    spend: float
    label: str = "Observed baseline"

    @property
    def bookings(self) -> float:
        return sum(s[JOURNEY_STAGES[-1]] for s in self.stages.values())

    @property
    def visitors(self) -> float:
        return sum(s[JOURNEY_STAGES[0]] for s in self.stages.values())

    @property
    def abv(self) -> float:
        return self.revenue / self.bookings if self.bookings else 0.0

    @property
    def discount_rate_on_discounted(self) -> float:
        """Discount as a share of gross value on the bookings that used an offer."""
        share = self.discounted_bookings_share or 0.0
        if not self.gross or not share or self.discount_cost is None:
            return 0.0
        return self.discount_cost / (self.gross * share)


def build_baseline(journey: pd.DataFrame, campaign: pd.DataFrame, start, end) -> Baseline:
    """Observed baseline for a date window. journey: weekly funnel; campaign: daily analytics frame."""
    j = journey[(journey["week_start"].dt.date >= start) & (journey["week_start"].dt.date <= end)]
    c = campaign[(campaign["date"].dt.date >= start) & (campaign["date"].dt.date <= end)]
    if j.empty or c.empty:
        raise ValueError("No journey or campaign data in this window.")
    stages = {ct: {s: float(g[s].sum()) for s in JOURNEY_STAGES} for ct, g in j.groupby("customer_type")}
    revenue = float(c["revenue"].sum())
    disc = float(c["discount_cost"].sum()) if "discount_cost" in c else None
    if "gross_booking_value" in c:
        gross = float(c["gross_booking_value"].sum())
    else:
        gross = revenue + disc if disc is not None else None      # revenue is net of discounts
    share = None
    if "offer_type" in c:
        tot = c["conversions"].sum()
        share = float(c.loc[c["offer_type"] != "No Offer", "conversions"].sum() / tot) if tot else None
    jb = sum(s[JOURNEY_STAGES[-1]] for s in stages.values())
    cb = float(c["conversions"].sum())
    if abs(jb - cb) > 0.5:
        # Journey weeks and calendar dates can differ at the window edges; scale revenue to the funnel's bookings.
        revenue = revenue * jb / cb if cb else revenue
        gross = gross * jb / cb if gross and cb else gross
        disc = disc * jb / cb if disc and cb else disc
    return Baseline(window=(start, end), stages=stages, revenue=revenue, gross=gross, discount_cost=disc,
                    discounted_bookings_share=share, spend=float(c["spend"].sum()))


@dataclass
class Levers:
    step_pp: dict[str, float] = field(default_factory=dict)     # step key -> +pp on that step's conversion
    overall_conversion_pp: float = 0.0                           # alternative to step levers
    returning_conversion_pp: float = 0.0
    ad_spend_pct: float = 0.0
    abv_pct: float = 0.0
    discount_rate_pp: float = 0.0                                # change in discount as % of gross on discounted bookings
    discount_elasticity: float = 0.0                             # % change in bookings per +1 pp discount (assumption)

    def scaled(self, f: float) -> "Levers":
        return Levers(step_pp={k: v * f for k, v in self.step_pp.items()}, overall_conversion_pp=self.overall_conversion_pp * f,
                      returning_conversion_pp=self.returning_conversion_pp * f, ad_spend_pct=self.ad_spend_pct * f,
                      abv_pct=self.abv_pct * f, discount_rate_pp=self.discount_rate_pp * f,
                      discount_elasticity=self.discount_elasticity)


def _rates(st: dict[str, float]) -> list[float]:
    return [st[b] / st[a] if st[a] else 0.0 for a, b in zip(JOURNEY_STAGES, JOURNEY_STAGES[1:])]


def _run_funnel(visitors: float, rates: list[float]) -> list[float]:
    out = [visitors]
    for r in rates:
        out.append(out[-1] * min(max(r, 0.0), 1.0))
    return out


@dataclass
class Projection:
    baseline: dict
    projected: dict
    incremental: dict
    waterfall: pd.DataFrame
    eligible: pd.DataFrame
    assumptions: list[str]
    warnings: list[str]


def _state(base: Baseline) -> dict:
    return {ct: {"visitors": st[JOURNEY_STAGES[0]], "rates": _rates(st)} for ct, st in base.stages.items()}


def _evaluate(base: Baseline, state: dict, abv: float, disc_rate: float, spend: float, margin: float | None) -> dict:
    bookings = sum(_run_funnel(s["visitors"], s["rates"])[-1] for s in state.values())
    visitors = sum(s["visitors"] for s in state.values())
    base_disc_rate = base.discount_rate_on_discounted
    share = base.discounted_bookings_share or 0.0
    # Gross per booking before discount, holding the observed relationship between gross and net.
    gross_per_booking = (base.gross / base.bookings) if base.gross and base.bookings else abv
    gross_per_booking *= abv / base.abv if base.abv else 1.0
    gross = bookings * gross_per_booking
    discount = gross * share * disc_rate if base.gross else 0.0
    base_disc_total = gross * share * base_disc_rate if base.gross else 0.0
    net = bookings * abv - (discount - base_disc_total)
    out = {"visitors": visitors, "bookings": bookings, "conversion_rate": bookings / visitors if visitors else None,
           "avg_booking_value": net / bookings if bookings else None, "gross_revenue": gross,
           "discount_cost": discount if base.gross else None, "net_revenue": net, "spend": spend}
    if margin is not None:
        out["contribution"] = net * margin - spend
    return out


def project(base: Baseline, lv: Levers, margin: float | None = None, mmm_spend_response=None) -> Projection:
    """Apply levers in order. mmm_spend_response(pct) -> ratio of modeled bookings (new / current), or None."""
    if lv.overall_conversion_pp and (any(lv.step_pp.values()) or lv.returning_conversion_pp):
        raise ValueError("Overall conversion and the funnel-step or returning-customer levers describe the same "
                         "improvement; use one or the other to avoid double counting.")
    warnings, assumptions = [], []
    state = _state(base)
    abv = base.abv
    base_disc_rate = base.discount_rate_on_discounted
    disc_rate = base_disc_rate
    spend = base.spend
    steps = []
    start = _evaluate(base, state, abv, disc_rate, spend, margin)
    prev = start

    def record(name: str, detail: str) -> None:
        nonlocal prev
        cur = _evaluate(base, state, abv, disc_rate, spend, margin)
        steps.append({"lever": name, "detail": detail, "bookings": cur["bookings"] - prev["bookings"],
                      "net_revenue": cur["net_revenue"] - prev["net_revenue"],
                      "spend": cur["spend"] - prev["spend"],
                      "contribution": (cur.get("contribution", 0) - prev.get("contribution", 0)) if margin is not None else None})
        prev = cur

    if lv.ad_spend_pct:
        if mmm_spend_response is None:
            warnings.append("Ad spend lever ignored: no validated marketing mix model is available for this data.")
        else:
            ratio = float(mmm_spend_response(lv.ad_spend_pct))
            for s in state.values():
                s["visitors"] *= ratio            # modeled demand change enters at the top of the funnel
            spend = base.spend * (1 + lv.ad_spend_pct / 100)
            assumptions.append(f"Ad spend {lv.ad_spend_pct:+.0f}% changes modeled bookings by {ratio - 1:+.2%} "
                               f"(educational MMM response curves, applied proportionally to every customer type).")
            record("Advertising spend", f"{lv.ad_spend_pct:+.0f}% spend")
    for k, pp in lv.step_pp.items():
        if not pp:
            continue
        i = STEP_KEYS.index(k)
        for s in state.values():
            s["rates"][i] = min(1.0, s["rates"][i] + pp / 100)
        assumptions.append(f"{STAGE_LABELS[JOURNEY_STAGES[i]]} to {STAGE_LABELS[k]}: step conversion {pp:+.2f} pp for "
                           f"everyone who reaches {STAGE_LABELS[JOURNEY_STAGES[i]]}; later steps keep their rates.")
        record(f"Funnel: {STAGE_LABELS[k]}", f"{pp:+.2f} pp step conversion")
    if lv.overall_conversion_pp:
        for s in state.values():
            cur_cr = _run_funnel(1.0, s["rates"])[-1]
            target = min(1.0, cur_cr + lv.overall_conversion_pp / 100)
            f = target / cur_cr if cur_cr else 1.0
            s["rates"][-1] = min(1.0, s["rates"][-1] * f)
        assumptions.append(f"Overall visitor-to-booking conversion {lv.overall_conversion_pp:+.2f} pp for every "
                           f"customer type (applied at the final step).")
        record("Overall conversion", f"{lv.overall_conversion_pp:+.2f} pp")
    if lv.returning_conversion_pp and "returning" in state:
        s = state["returning"]
        cur_cr = _run_funnel(1.0, s["rates"])[-1]
        target = min(1.0, cur_cr + lv.returning_conversion_pp / 100)
        s["rates"][-1] = min(1.0, s["rates"][-1] * (target / cur_cr if cur_cr else 1.0))
        assumptions.append(f"Returning-customer conversion {lv.returning_conversion_pp:+.2f} pp (returning visitors only).")
        record("Returning conversion", f"{lv.returning_conversion_pp:+.2f} pp")
    if lv.discount_rate_pp:
        if not base.gross:
            warnings.append("Discount lever ignored: the data has no gross booking value or discount cost.")
        else:
            disc_rate = max(0.0, base_disc_rate + lv.discount_rate_pp / 100)
            if lv.discount_elasticity:
                f = 1 + lv.discount_elasticity / 100 * lv.discount_rate_pp
                for s in state.values():
                    s["rates"][-1] = min(1.0, s["rates"][-1] * f)
                assumptions.append(f"Each +1 pp of discount changes bookings by {lv.discount_elasticity:+.1f}% "
                                   f"(your assumption; not estimated from this data).")
            else:
                assumptions.append("Discount change assumed to have no effect on booking volume (no demand response "
                                   "entered). Only the cost changes.")
            assumptions.append(f"Discount on discounted bookings moves from {base_disc_rate:.1%} to {disc_rate:.1%} of "
                               f"gross value ({(base.discounted_bookings_share or 0):.0%} of bookings use an offer).")
            record("Discount level", f"{lv.discount_rate_pp:+.1f} pp of gross")
    if lv.abv_pct:
        abv = base.abv * (1 + lv.abv_pct / 100)
        assumptions.append(f"Average booking value {lv.abv_pct:+.1f}% on every booking.")
        record("Average booking value", f"{lv.abv_pct:+.1f}%")
    end = _evaluate(base, state, abv, disc_rate, spend, margin)
    inc = {k: (end[k] - start[k]) if isinstance(end.get(k), (int, float)) and isinstance(start.get(k), (int, float)) else None
           for k in end}
    if inc.get("conversion_rate") is not None:
        inc["conversion_rate"] = inc["conversion_rate"] * 100     # pp
    if margin is None:
        assumptions.append("Contribution not shown: enter a contribution margin (an assumption) to estimate it.")
    else:
        assumptions.append(f"Contribution = net revenue x {margin:.0%} margin (assumption) - marketing spend.")
    wf = pd.DataFrame(steps, columns=["lever", "detail", "bookings", "net_revenue", "spend", "contribution"])
    # Eligible population per step (who the step-level levers act on).
    elig = []
    for i, k in enumerate(STEP_KEYS):
        frm = JOURNEY_STAGES[i]
        n = sum(st[frm] for st in base.stages.values())
        conv = sum(st[k] for st in base.stages.values())
        elig.append({"step": f"{STAGE_LABELS[frm]} to {STAGE_LABELS[k]}", "key": k, "eligible": n,
                     "current_step_conversion": conv / n if n else None,
                     "bookings_per_1pp": per_pp_bookings(base, k)})
    return Projection(baseline=start, projected=end, incremental=inc, waterfall=wf, eligible=pd.DataFrame(elig),
                      assumptions=assumptions, warnings=warnings)


def per_pp_bookings(base: Baseline, step_key: str) -> float:
    """Incremental bookings from +1 pp on one step, holding the other steps' rates (uses the eligible population)."""
    lv = Levers(step_pp={step_key: 1.0})
    st = _state(base)
    before = sum(_run_funnel(s["visitors"], s["rates"])[-1] for s in st.values())
    i = STEP_KEYS.index(step_key)
    for s in st.values():
        s["rates"][i] = min(1.0, s["rates"][i] + 0.01)
    after = sum(_run_funnel(s["visitors"], s["rates"])[-1] for s in st.values())
    del lv
    return after - before


def scenario_set(base: Baseline, lv: Levers, margin: float | None = None, mmm_spend_response=None,
                 factors=(("Conservative", 0.5), ("Expected", 1.0), ("Optimistic", 1.5))) -> pd.DataFrame:
    rows = []
    for name, f in factors:
        p = project(base, lv.scaled(f), margin, mmm_spend_response)
        rows.append({"scenario": name, "lever_scale": f, "incremental_bookings": p.incremental["bookings"],
                     "incremental_net_revenue": p.incremental["net_revenue"],
                     "incremental_spend": p.incremental["spend"],
                     "incremental_contribution": p.incremental.get("contribution")})
    return pd.DataFrame(rows)


def break_even(base: Baseline, step_key: str, cost: float, margin: float) -> dict:
    """Step-conversion improvement (pp) needed for incremental contribution to cover a cost over the window."""
    if not 0 < margin < 1:
        raise ValueError("Margin must be between 0 and 1.")
    per_pp_contrib = per_pp_bookings(base, step_key) * base.abv * margin
    pp = cost / per_pp_contrib if per_pp_contrib > 0 else None
    return {"required_pp": pp, "contribution_per_pp": per_pp_contrib, "cost": cost, "margin": margin}


def sensitivity_grid(base: Baseline, step_key: str = "complete_booking", pp_values=(0.0, 0.5, 1.0, 1.5, 2.0),
                     abv_values=(-5.0, -2.5, 0.0, 2.5, 5.0)) -> pd.DataFrame:
    grid = []
    for a in abv_values:
        row = {"abv_change_pct": a}
        for pp in pp_values:
            row[f"{pp:+.1f} pp"] = project(base, Levers(step_pp={step_key: pp}, abv_pct=a)).incremental["net_revenue"]
        grid.append(row)
    return pd.DataFrame(grid)


def stage_opportunities(base: Baseline) -> pd.DataFrame:
    """Revenue opportunity of +1 pp at each step (eligible population x downstream rates x booking value)."""
    rows = []
    for i, k in enumerate(STEP_KEYS):
        b = per_pp_bookings(base, k)
        rows.append({"step": f"{STAGE_LABELS[JOURNEY_STAGES[i]]} to {STAGE_LABELS[k]}", "key": k,
                     "incremental_bookings_per_pp": b, "incremental_revenue_per_pp": b * base.abv})
    return pd.DataFrame(rows)


def mmm_spend_response_fn(mmm_result):
    """Turn an MMM into a ratio function: modeled bookings at (1 + pct) x current spend / modeled bookings now."""
    def f(pct: float) -> float:
        base = float(np.mean(mmm_result.baseline[-13:]))
        cur = base + sum(float(mmm_result.response(c, mmm_result.current_spend(c))) for c in mmm_result.channels)
        new = base + sum(float(mmm_result.response(c, mmm_result.current_spend(c) * (1 + pct / 100)))
                         for c in mmm_result.channels)
        return new / cur if cur else 1.0
    return f
