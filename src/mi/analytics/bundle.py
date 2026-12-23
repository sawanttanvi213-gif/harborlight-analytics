"""Load a brand's latest analytics datasets and compute the default analytics summary (no Streamlit, no AI).

Used by the AI briefing (to build verified facts), the reports page and the offline workflow script. Everything is
read through the repository with the brand's ID, so one brand's data can never feed another brand's summary.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from . import abtest, cohorts, funnel, offers, regression, yoy
from .datasets import validate_dataset
from .facts import build_analytics_facts
from .validation import validate_performance_csv


def performance_frame(ds: dict) -> pd.DataFrame | None:
    df, _ = validate_performance_csv(ds["csv_text"])
    return None if df is None else yoy.from_performance(df)


def dataset_frame(ds: dict) -> pd.DataFrame | None:
    df, _ = validate_dataset(ds["kind"], ds["csv_text"])
    return df


def default_window(df: pd.DataFrame) -> tuple[date, date]:
    """Latest calendar year in the data if it is complete, otherwise the latest 365 days."""
    dmax = df["date"].max().date()
    dmin = df["date"].min().date()
    if dmax.month == 12 and dmax.day == 31 and date(dmax.year, 1, 1) >= dmin:
        return date(dmax.year, 1, 1), dmax
    start = (pd.Timestamp(dmax) - pd.Timedelta(days=364)).date()
    return max(start, dmin), dmax


def pick_campaign_dataset(perf_datasets: list[dict]) -> dict | None:
    """Prefer the most recent dataset that has a customer_type breakdown (needed for cohort denominators)."""
    for ds in perf_datasets:
        if "customer_type" in (ds.get("validation") or {}).get("optional_columns_present", []):
            return ds
    return perf_datasets[0] if perf_datasets else None


@dataclass
class AnalyticsBundle:
    window: tuple[date, date] | None = None
    yoy: object | None = None
    cohort_table: pd.DataFrame | None = None
    cohort_checks: dict | None = None
    funnel_table: pd.DataFrame | None = None
    friction: list[dict] = field(default_factory=list)
    offer_table: pd.DataFrame | None = None
    offer_warnings: list[str] = field(default_factory=list)
    ab_results: dict = field(default_factory=dict)
    model: object | None = None
    data_labels: list[str] = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def facts(self) -> dict[str, dict]:
        return build_analytics_facts(self.yoy, self.cohort_table, self.funnel_table, self.friction, self.offer_table,
                                     self.ab_results, self.model)


def _label(ds: dict) -> str:
    if ds["source_label"].startswith("demo"):
        return ds["name"]
    return ds["name"] if "user upload" in ds["name"] else f"{ds['name']} (user upload)"


def compute_bundle(repo, brand_id: str, window: tuple[date, date] | None = None, include_model: bool = True) -> AnalyticsBundle:
    b = AnalyticsBundle()
    camp_ds = pick_campaign_dataset(repo.list_perf_datasets(brand_id))
    camp = performance_frame(camp_ds) if camp_ds else None
    if camp is not None and len(camp):
        b.window = window or default_window(camp)
        b.yoy = yoy.yoy_compare(camp, *b.window)
        b.sources["campaign"] = camp_ds["id"]
        b.data_labels.append(_label(camp_ds))
        if include_model:
            table, labels = regression.build_weekly(camp)
            feats = regression.allowed_features(table)
            try:
                b.model = regression.run_model(table, feats, "bookings", labels=labels)
            except ValueError as exc:
                b.notes.append(f"Response model not fitted: {exc}")
    cohort_ds = repo.latest_analytics_dataset(brand_id, "cohort")
    if cohort_ds:
        bk = dataset_frame(cohort_ds)
        if bk is not None and len(bk):
            w = b.window or (bk["booking_date"].min().date(), bk["booking_date"].max().date())
            den = cohorts.visitor_denominators(camp, *w) if camp is not None else None
            b.cohort_table, b.cohort_checks = cohorts.cohort_summary(bk, *w, den)
            b.sources["cohort"] = cohort_ds["id"]
            b.data_labels.append(_label(cohort_ds))
    journey_ds = repo.latest_analytics_dataset(brand_id, "journey")
    if journey_ds:
        j = dataset_frame(journey_ds)
        if j is not None and len(j):
            if b.window:
                j = j[(j["week_start"].dt.date >= b.window[0]) & (j["week_start"].dt.date <= b.window[1])]
            if len(j):
                b.funnel_table = funnel.funnel_table(j)
                b.friction = funnel.friction_points(b.funnel_table)
                b.sources["journey"] = journey_ds["id"]
                b.data_labels.append(_label(journey_ds))
    offer_ds = repo.latest_analytics_dataset(brand_id, "offer")
    if offer_ds:
        o = dataset_frame(offer_ds)
        if o is not None and len(o):
            if b.window:
                o = o[(o["month"].dt.date >= date(b.window[0].year, b.window[0].month, 1)) & (o["month"].dt.date <= b.window[1])]
            if len(o):
                b.offer_table = offers.offer_table(o)
                b.offer_warnings = offers.comparability_warnings(b.offer_table, offers.offer_by_customer_type(o))
                b.sources["offer"] = offer_ds["id"]
                b.data_labels.append(_label(offer_ds))
    # Experiments: saved, human-reviewed results first; otherwise the brand's experiment-results dataset.
    for r in repo.list_experiment_results(brand_id):
        exp = repo.get_experiment(r["experiment_id"], brand_id)
        key = exp["title"] if exp else r["experiment_id"]
        b.ab_results.setdefault(key[:40], r["stats"])
    if not b.ab_results:
        exp_ds = repo.latest_analytics_dataset(brand_id, "experiment")
        if exp_ds:
            e = dataset_frame(exp_ds)
            if e is not None:
                for key, arms in abtest.results_from_rows(e).items():
                    if "control" in arms and "treatment" in arms:
                        design = arms["design_type"] if arms["design_type"] in {"randomized_ab", "observational"} else "observational"
                        res = abtest.analyze_ab(arms["control"]["units"], arms["control"]["conversions"],
                                                arms["treatment"]["units"], arms["treatment"]["conversions"], design)
                        b.ab_results[key] = res.to_dict()
                b.data_labels.append(_label(exp_ds))
    return b


# ---------------------------------------------------------------- decision pack (v0.3): one source of truth
@dataclass
class DecisionPack:
    """Everything the executive overview, decision pages, reports and AI recommendations share."""

    bundle: AnalyticsBundle
    campaign: pd.DataFrame | None = None
    journey: pd.DataFrame | None = None
    offers_frame: pd.DataFrame | None = None
    cohort_frame: pd.DataFrame | None = None
    baseline: object | None = None
    stage_opps: pd.DataFrame | None = None
    funnel_losses: dict = field(default_factory=dict)
    fair_offers: pd.DataFrame | None = None
    eligibility: pd.DataFrame | None = None
    completion_1pp: dict | None = None
    period: object | None = None
    forecast: object | None = None
    forecast_future: pd.DataFrame | None = None
    mmm: object | None = None
    repeat: dict | None = None
    notes: list[str] = field(default_factory=list)

    def facts(self) -> dict[str, dict]:
        from .decision_facts import build_decision_facts
        f = dict(self.bundle.facts())
        f.update(build_decision_facts(
            self.funnel_losses, self.stage_opps, self.fair_offers, self.completion_1pp,
            (self.forecast, self.forecast_future) if self.forecast is not None else None,
            self.period, self.mmm, self.repeat))
        return f


def compute_decision_pack(repo, brand_id: str, window: tuple[date, date] | None = None, include_forecast: bool = True,
                          mmm_result=None, margin: float = 0.30, initiative_cost: float = 50_000.0) -> DecisionPack:
    from . import forecasting, periods, scenarios
    b = compute_bundle(repo, brand_id, window)
    p = DecisionPack(bundle=b)
    camp_ds = pick_campaign_dataset(repo.list_perf_datasets(brand_id))
    p.campaign = performance_frame(camp_ds) if camp_ds else None
    for kind, attr in (("journey", "journey"), ("offer", "offers_frame"), ("cohort", "cohort_frame")):
        ds = repo.latest_analytics_dataset(brand_id, kind)
        if ds:
            setattr(p, attr, dataset_frame(ds))
    if b.funnel_table is not None:
        p.funnel_losses = funnel.largest_losses(b.funnel_table)
    if p.campaign is not None and p.journey is not None and b.window:
        try:
            p.baseline = scenarios.build_baseline(p.journey, p.campaign, *b.window)
            p.stage_opps = scenarios.stage_opportunities(p.baseline)
            proj = scenarios.project(p.baseline, scenarios.Levers(step_pp={"complete_booking": 1.0}), margin=margin)
            be = scenarios.break_even(p.baseline, "complete_booking", initiative_cost, margin)
            p.completion_1pp = {"bookings": proj.incremental["bookings"], "net_revenue": proj.incremental["net_revenue"],
                                "break_even_pp": be["required_pp"], "cost_label": f"${initiative_cost:,.0f}"}
        except ValueError as exc:
            p.notes.append(f"Scenario baseline not available: {exc}")
    if p.offers_frame is not None and len(p.offers_frame):
        o = p.offers_frame
        if b.window:
            o = o[(o["month"].dt.date >= date(b.window[0].year, b.window[0].month, 1)) & (o["month"].dt.date <= b.window[1])]
        p.eligibility = offers.eligibility(o)
        p.fair_offers = offers.fair_comparison(o)
    if p.cohort_frame is not None and len(p.cohort_frame) and b.window:
        p.repeat = cohorts.repeat_rate(p.cohort_frame, *b.window)
    if p.campaign is not None and b.window:
        try:
            p.period = periods.compare(p.campaign, *b.window, mode="yoy")
        except ValueError as exc:
            p.notes.append(f"Period comparison not available: {exc}")
        if include_forecast:
            try:
                p.forecast = forecasting.run_forecast(p.campaign, "bookings")
                p.forecast_future = forecasting.future_forecast(p.forecast, p.campaign, weeks=4)
            except ValueError as exc:
                p.notes.append(f"Forecast not available: {exc}")
    p.mmm = mmm_result
    return p
