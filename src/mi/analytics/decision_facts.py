"""Extra verified facts for decision support: funnel losses, fair offer comparisons, scenario sizing, forecasts,
period drivers and MMM status. Same contract as facts.py: Python calculates, the AI may only cite fact ids.
"""

from __future__ import annotations

import pandas as pd

from .facts import FactTable, _slug


def build_decision_facts(funnel_losses: dict | None = None, stage_opps: pd.DataFrame | None = None,
                         fair_offers: pd.DataFrame | None = None, scenario: dict | None = None,
                         forecast=None, period=None, mmm=None, repeat: dict | None = None) -> dict[str, dict]:
    t = FactTable()
    if funnel_losses:
        t.add("funnel.largest_absolute_step", "Funnel step losing the most visitors", funnel_losses["absolute_step"], "text")
        t.add("funnel.largest_absolute_loss", "Visitors lost at that step", funnel_losses["absolute_loss"], "int")
        t.add("funnel.largest_relative_step", "Funnel step with the highest abandonment rate", funnel_losses["relative_step"], "text")
        t.add("funnel.largest_relative_rate", "Abandonment rate at that step", funnel_losses["relative_rate"], "pct")
    if stage_opps is not None and not stage_opps.empty:
        top = stage_opps.sort_values("incremental_revenue_per_pp", ascending=False).iloc[0]
        t.add("scenario.top_step", "Funnel step where +1 pp conversion adds the most revenue (projection)", top["step"], "text")
        t.add("scenario.top_step_bookings_per_pp", "Projected extra bookings per +1 pp at that step",
              top["incremental_bookings_per_pp"], "number")
        t.add("scenario.top_step_revenue_per_pp", "Projected extra net revenue per +1 pp at that step",
              top["incremental_revenue_per_pp"], "currency")
    if scenario:
        t.add("scenario.completion_1pp_bookings", "Projected extra bookings from +1 pp booking completion", scenario.get("bookings"), "number")
        t.add("scenario.completion_1pp_revenue", "Projected extra net revenue from +1 pp booking completion", scenario.get("net_revenue"), "currency")
        if scenario.get("break_even_pp") is not None:
            t.add("scenario.break_even_pp", f"Completion lift needed to cover a {scenario['cost_label']} cost (pp)",
                  scenario["break_even_pp"], "pp")
    if fair_offers is not None and not fair_offers.empty:
        for _, r in fair_offers.iterrows():
            if r["offer_type"] == "No Offer" or pd.isna(r["difference_vs_no_offer_pp"]):
                continue
            o = _slug(r["offer_type"])
            t.add(f"offer.{o}.returning_diff_pp", f"{r['offer_type']} vs No Offer among returning customers "
                  "(conversion difference, observational)", r["difference_vs_no_offer_pp"], "pp")
            t.add(f"offer.{o}.returning_diff_ci", f"{r['offer_type']} vs No Offer 95% interval (returning customers)",
                  f"{r['diff_low_pp']:+.2f} to {r['diff_high_pp']:+.2f} pp", "text")
    if forecast is not None:
        from .forecasting import MODEL_NAMES
        rep, fut = forecast if isinstance(forecast, tuple) else (forecast, None)
        m = rep.metrics.set_index(["model", "split"])
        tg = rep.target
        t.add(f"forecast.{tg}.model", f"Selected weekly {tg} forecast model", MODEL_NAMES[rep.selected], "text")
        t.add(f"forecast.{tg}.test_wape", f"Weekly {tg} forecast error on held-out weeks (WAPE)",
              m.loc[(rep.selected, "test"), "wape"], "pct")
        t.add(f"forecast.{tg}.naive_wape", "Seasonal-naive error on the same weeks (WAPE)",
              m.loc[("seasonal_naive", "test"), "wape"], "pct")
        if fut is not None and len(fut):
            t.add(f"forecast.{tg}.next_total", f"Forecast {tg}, next {len(fut)} weeks (total, projection)",
                  float(fut["forecast"].sum()), "currency" if tg == "revenue" else "number")
    if period is not None:
        (s_, e_), (ps, pe) = period.current_window, period.prior_window
        t.add("period.windows", "Period comparison", f"{s_} to {e_} vs {ps} to {pe}", "text")
        ch = period.table.set_index("key")
        for k, lab in [("revenue", "revenue"), ("bookings", "bookings")]:
            if k in ch.index and ch.loc[k, "change"] is not None and not pd.isna(ch.loc[k, "change"]):
                t.add(f"period.{k}.change", f"Change in {lab} vs the comparison period", ch.loc[k, "change"], "signed_pct")
        if period.drivers is not None:
            keys = {"Traffic (visitors)": "traffic", "Conversion rate": "conversion", "Average booking value": "booking_value"}
            for _, d in period.drivers.iterrows():
                t.add(f"period.driver.{keys[d['driver']]}", f"Revenue change explained by {d['driver'].lower()}",
                      d["effect"], "currency")
    if mmm is not None:
        t.add("mmm.label", "Model type", "Educational MMM prototype (not causal proof)", "text")
        t.add("mmm.gate", "MMM quality gate", "passed" if mmm.gate["passed"] else "failed", "text")
        t.add("mmm.test_wape", "MMM holdout error (WAPE)", mmm.test_metrics["wape"], "pct")
        for _, r in mmm.roas.iterrows():
            t.add(f"mmm.{r['key']}.iroas", f"Modeled incremental ROAS: {r['channel']} (not causal proof)",
                  r["incremental_roas"], "number")
    if repeat and repeat.get("repeat_rate") is not None:
        t.add("cohort.repeat_rate", "Share of customers with two or more bookings in the window", repeat["repeat_rate"], "pct")
    return t.facts
