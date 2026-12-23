"""Verified analytics facts for the AI briefing.

Python computes every number here. The language model receives only {id, label, value} triples and must cite them
through {{fact_id}} placeholders; the UI substitutes the verified display value. Same contract as kpis.build_facts.
"""

from __future__ import annotations

import math
import re

import pandas as pd


def _fmt(value, kind: str) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    if kind == "currency":
        return f"-${abs(value):,.2f}" if value < 0 else f"${value:,.2f}"
    if kind == "pct":
        return f"{value * 100:.2f}%"
    if kind == "signed_pct":
        return f"{value * 100:+.2f}%"
    if kind == "pp":
        return f"{value:+.2f} pp"
    if kind == "int":
        return f"{value:,.0f}"
    if kind == "p":
        return "< 0.0001" if value < 0.0001 else f"{value:.4f}"
    if kind == "text":
        return str(value)
    return f"{value:,.2f}"


def _slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", str(value)).strip("_")


class FactTable:
    def __init__(self) -> None:
        self.facts: dict[str, dict] = {}

    def add(self, fid: str, label: str, value, kind: str) -> None:
        num = None if kind == "text" or value is None else float(value)
        self.facts[fid] = {"label": label, "value": num, "kind": kind, "display": _fmt(value, kind)}


def build_analytics_facts(yoy_result=None, cohort_table: pd.DataFrame | None = None,
                          funnel_tbl: pd.DataFrame | None = None, friction: list[dict] | None = None,
                          offer_tbl: pd.DataFrame | None = None, ab_results: dict | None = None,
                          model=None) -> dict[str, dict]:
    t = FactTable()
    if yoy_result is not None:
        (s, e), (ps, pe) = yoy_result.current_window, yoy_result.prior_window
        t.add("yoy.window", "Selected window", f"{s} to {e}", "text")
        t.add("yoy.prior_window", "Prior-year window", f"{ps} to {pe}", "text")
        t.add("yoy.status", "Prior-year data status", yoy_result.status.replace("_", " "), "text")
        cur, pri, ch = yoy_result.current, yoy_result.prior or {}, yoy_result.changes
        for key, label, kind in [("revenue", "revenue", "currency"), ("spend", "spend", "currency"),
                                 ("conversions", "bookings", "int"), ("avg_booking_value", "average booking value", "currency")]:
            name = "bookings" if key == "conversions" else key
            t.add(f"yoy.{name}.current", f"Selected-window {label}", cur.get(key), kind)
            t.add(f"yoy.{name}.prior", f"Prior-year {label}", pri.get(key), kind)
            t.add(f"yoy.{name}.growth", f"Year-over-year change in {label}", ch.get(key), "signed_pct")
        t.add("yoy.conversion_rate.current", "Selected-window conversion rate", cur.get("conversion_rate"), "pct")
        t.add("yoy.conversion_rate.prior", "Prior-year conversion rate", pri.get("conversion_rate"), "pct")
        t.add("yoy.conversion_rate.change_pp", "Year-over-year change in conversion rate (percentage points)",
              ch.get("conversion_rate"), "pp")
    if cohort_table is not None and not cohort_table.empty:
        for _, r in cohort_table.iterrows():
            c = r["customer_class"]
            lab = "First-time" if c == "first_time" else "Returning"
            t.add(f"cohort.{c}.customers", f"{lab} customers (unique)", r["customers"], "int")
            t.add(f"cohort.{c}.bookings", f"{lab} customer bookings", r["bookings"], "int")
            t.add(f"cohort.{c}.revenue", f"{lab} customer revenue", r["revenue"], "currency")
            t.add(f"cohort.{c}.revenue_share", f"{lab} customers' share of revenue", r["revenue_share"], "pct")
            t.add(f"cohort.{c}.avg_booking_value", f"{lab} customer average booking value", r["avg_booking_value"], "currency")
            if r.get("conversion_rate") is not None and not pd.isna(r.get("conversion_rate")):
                t.add(f"cohort.{c}.conversion_rate", f"{lab} visitor conversion rate (booking-level)", r["conversion_rate"], "pct")
    if funnel_tbl is not None and not funnel_tbl.empty:
        first, last = funnel_tbl.iloc[0], funnel_tbl.iloc[-1]
        t.add("funnel.landing_visitors", "Visitors at the landing page", first["visitors"], "int")
        t.add("funnel.completed_bookings", "Completed bookings in the funnel", last["visitors"], "int")
        t.add("funnel.overall_conversion", "Overall booking conversion (landing to complete)", last["share_of_landing"], "pct")
        for _, r in funnel_tbl.iloc[1:].iterrows():
            k = r["stage_key"]
            t.add(f"funnel.{k}.visitors", f"Visitors reaching {r['stage']}", r["visitors"], "int")
            t.add(f"funnel.{k}.step_conversion", f"Conversion into {r['stage']} from the previous stage", r["step_conversion"], "pct")
            t.add(f"funnel.{k}.drop_off_pct", f"Drop-off before {r['stage']}", r["drop_off_pct"], "pct")
        for i, f in enumerate(friction or [], start=1):
            t.add(f"funnel.friction_{i}", f"Friction point #{i} (largest observed drop-off)", f"{f['from']} to {f['to']}", "text")
    if offer_tbl is not None and not offer_tbl.empty:
        for _, r in offer_tbl.iterrows():
            o = _slug(r["offer_type"])
            t.add(f"offer.{o}.visitors", f"{r['offer_type']} visitors", r["visitors"], "int")
            t.add(f"offer.{o}.bookings", f"{r['offer_type']} bookings", r["bookings"], "int")
            t.add(f"offer.{o}.conversion_rate", f"{r['offer_type']} conversion rate", r["conversion_rate"], "pct")
            t.add(f"offer.{o}.avg_booking_value", f"{r['offer_type']} average booking value", r["avg_booking_value"], "currency")
            if r.get("discount_per_booking") is not None and not pd.isna(r.get("discount_per_booking")):
                t.add(f"offer.{o}.discount_per_booking", f"{r['offer_type']} discount cost per booking", r["discount_per_booking"], "currency")
    for key, res in (ab_results or {}).items():
        k = _slug(key)
        t.add(f"exp.{k}.design", f"{key} design", "randomized A/B" if res["design_type"] == "randomized_ab" else "observational", "text")
        t.add(f"exp.{k}.control_rate", f"{key} control conversion rate", res["control_rate"], "pct")
        t.add(f"exp.{k}.treatment_rate", f"{key} treatment conversion rate", res["treatment_rate"], "pct")
        t.add(f"exp.{k}.abs_lift_pp", f"{key} absolute difference (treatment minus control)",
              None if res["absolute_lift"] is None else res["absolute_lift"] * 100, "pp")
        lo, hi = res["absolute_lift_ci"]
        t.add(f"exp.{k}.abs_lift_ci", f"{key} 95% interval for the difference",
              "n/a" if lo is None else f"{lo * 100:+.2f} to {hi * 100:+.2f} pp", "text")
        t.add(f"exp.{k}.p_value", f"{key} p-value ({res['test'].split(' (')[0]})", res["p_value"], "p")
        t.add(f"exp.{k}.units_total", f"{key} total units", res["control_units"] + res["treatment_units"], "int")
    if model is not None:
        t.add("model.label", "Model type", "Exploratory response model (not a validated MMM)", "text")
        t.add("model.outcome", "Model outcome", f"weekly {model.outcome}", "text")
        t.add("model.test_weeks", "Holdout weeks", model.n_test, "int")
        t.add("model.test_mape", "Holdout mean absolute percentage error", model.test_metrics.get("mape"), "pct")
        t.add("model.test_r2", "Holdout R squared", model.test_metrics.get("r2"), "number")
        sn = model.baselines.get("seasonal_naive")
        if sn:
            t.add("model.seasonal_naive_mape", "Seasonal-naive baseline error (same week last year)", sn.get("mape"), "pct")
        for _, r in model.coefficients.iterrows():
            if r["input"].startswith("spend_"):
                t.add(f"model.coef.{r['input']}", f"Association: {r['label']} (per $1,000, not causal)", r["coefficient"], "number")
    return t.facts
