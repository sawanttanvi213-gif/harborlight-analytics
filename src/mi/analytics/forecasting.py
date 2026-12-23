"""Weekly forecasting: seasonal-naive baseline vs regularized regression vs gradient-boosted trees.

Design rules
- Chronological split: train, then validation (model selection), then test (final, untouched until the end).
- Time-series cross-validation inside the training weeks only, for hyperparameters.
- No future leakage: inputs are either planned in advance (spend plan, promotion calendar, holidays, calendar terms)
  or lagged (last week's outcome, last week's customer and offer mix). Same-week outcomes like visitors are blocked.
- A complex model is selected only if it beats the seasonal-naive baseline on the validation weeks.
- Prediction intervals are empirical: quantiles of out-of-sample residuals, widened with the forecast horizon.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import timedelta

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .regression import _holiday_dates, build_weekly

TARGETS = {"bookings": "Weekly bookings", "revenue": "Weekly revenue (USD)", "conversion_rate": "Weekly booking conversion rate"}
MODEL_NAMES = {"seasonal_naive": "Seasonal naive (same week last year)", "ridge": "Ridge regression",
               "gbm": "Gradient-boosted trees"}
BLOCKED = {"visitors": "Same-week outcome: it is only known after the week ends.",
           "clicks": "Same-week outcome.", "conversions": "This is the target (or part of it).",
           "revenue": "Target or same-week outcome.", "bookings": "Target or same-week outcome."}


def weekly_table(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """Weekly frame with targets, planned inputs and lagged mix variables. df is the analytics-schema daily frame."""
    t, labels = build_weekly(df)
    d = df.copy()
    d["week_start"] = (d["date"] - pd.to_timedelta(d["date"].dt.weekday, unit="D")).dt.normalize()
    vis = d.groupby("week_start")["visitors"].sum()
    t["visitors"] = t["week_start"].map(vis).astype(float)
    t["conversion_rate"] = t["bookings"] / t["visitors"].where(t["visitors"] > 0)
    if "customer_type" in d and (d["customer_type"] != "not recorded").any():
        ret = d[d["customer_type"] == "returning"].groupby("week_start")["visitors"].sum()
        t["returning_share"] = (t["week_start"].map(ret).fillna(0) / t["visitors"]).astype(float)
    if "offer_type" in d and (d["offer_type"] != "not recorded").any():
        off = d[d["offer_type"] != "No Offer"].groupby("week_start")["visitors"].sum()
        t["offer_share"] = (t["week_start"].map(off).fillna(0) / t["visitors"]).astype(float)
    return t, labels


def add_lags(t: pd.DataFrame, target: str) -> pd.DataFrame:
    out = t.copy()
    out["lag1"] = out[target].shift(1)
    out["lag2"] = out[target].shift(2)
    out["lag52"] = out[target].shift(52)
    for col in ("returning_share", "offer_share"):
        if col in out:
            out[f"{col}_lag1"] = out[col].shift(1)
    return out


def feature_list(t: pd.DataFrame) -> list[str]:
    planned = [c for c in t.columns if c.startswith("spend_")] + [c for c in
               ("promo_days", "holiday_days", "trend", "season_sin1", "season_cos1", "season_sin2", "season_cos2") if c in t]
    lagged = [c for c in ("lag1", "lag2", "returning_share_lag1", "offer_share_lag1") if c in t]
    return planned + lagged


FEATURE_LABELS = {"lag1": "Last week's value of the target", "lag2": "Value two weeks ago",
                  "returning_share_lag1": "Last week's share of returning-customer visitors",
                  "offer_share_lag1": "Last week's share of visitors shown an offer"}


def _m(y, p) -> dict[str, float]:
    y, p = np.asarray(y, float), np.asarray(p, float)
    ok = ~np.isnan(p)
    y, p = y[ok], p[ok]
    if len(y) == 0:
        return {"mae": float("nan"), "rmse": float("nan"), "wape": float("nan"), "n": 0}
    e = y - p
    return {"mae": float(np.abs(e).mean()), "rmse": float(np.sqrt((e ** 2).mean())),
            "wape": float(np.abs(e).sum() / np.abs(y).sum()) if np.abs(y).sum() else float("nan"), "n": int(len(y))}


def _make(name: str, params: dict):
    if name == "ridge":
        return make_pipeline(StandardScaler(), Ridge(alpha=params.get("alpha", 1.0)))
    return GradientBoostingRegressor(n_estimators=params.get("n", 200), max_depth=params.get("depth", 2),
                                     learning_rate=0.05, subsample=0.8, min_samples_leaf=4, random_state=11)


GRIDS = {"ridge": [{"alpha": a} for a in (0.3, 1.0, 3.0, 10.0, 30.0)],
         "gbm": [{"n": n, "depth": d} for n in (150, 300) for d in (2, 3)]}


def _tscv(name: str, X: np.ndarray, y: np.ndarray, folds: int = 4, horizon: int = 8) -> dict:
    best = None
    for params in GRIDS[name]:
        errs = []
        for f in range(folds):
            end = len(y) - (folds - f) * horizon
            if end < 30:
                continue
            mdl = _make(name, params).fit(X[:end], y[:end])
            p = mdl.predict(X[end:end + horizon])
            errs.append(np.abs(y[end:end + horizon] - p).sum() / np.abs(y[end:end + horizon]).sum())
        score = float(np.mean(errs)) if errs else float("inf")
        if best is None or score < best[0]:
            best = (score, params)
    return {"cv_wape": best[0], "params": best[1]}


@dataclass
class ForecastReport:
    target: str
    table: pd.DataFrame                    # weekly rows with actual and per-model predictions, split label
    features: list[str]
    feature_labels: dict[str, str]
    metrics: pd.DataFrame                  # model x split metrics
    selected: str
    selection_reason: str
    cv: dict
    importance: pd.DataFrame
    interval_q: tuple[float, float]        # residual quantiles (10th, 90th) of the selected model, out of sample
    test_coverage: float | None
    models: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    def explain(self) -> str:
        m = self.metrics.set_index(["model", "split"])
        sel = m.loc[(self.selected, "test")]
        base = m.loc[("seasonal_naive", "test")]
        unit = "bookings" if self.target == "bookings" else ("dollars" if self.target == "revenue" else "percentage points")
        mae = sel["mae"] * (100 if self.target == "conversion_rate" else 1)
        txt = (f"On the 12 most recent weeks, which no model saw while being built, the chosen model "
               f"({MODEL_NAMES[self.selected]}) was off by about {mae:,.2f} {unit} per week on average, an error of "
               f"{sel['wape']:.1%} of the actual total.")
        if self.selected != "seasonal_naive" and not math.isnan(base["wape"]):
            better = base["wape"] - sel["wape"]
            txt += (f" Simply repeating last year's value would have been off by {base['wape']:.1%}, so the model is "
                    f"{'better' if better > 0 else 'not better'} than that simple rule by {abs(better) * 100:.1f} points.")
        return txt


def run_forecast(df: pd.DataFrame, target: str = "bookings", test_weeks: int = 12, val_weeks: int = 12) -> ForecastReport:
    if target not in TARGETS:
        raise ValueError(f"Unknown target {target}")
    t, labels = weekly_table(df)
    if len(t) < 60:
        raise ValueError(f"Forecasting needs at least 60 full weeks; this data has {len(t)}.")
    t = add_lags(t, target)
    feats = feature_list(t)
    data = t.dropna(subset=["lag1", "lag2", target] + [f for f in feats if f.endswith("_lag1")]).reset_index(drop=True)
    n = len(data)
    i_val, i_test = n - test_weeks - val_weeks, n - test_weeks
    split = np.array(["train"] * i_val + ["validation"] * val_weeks + ["test"] * test_weeks)
    X, y = data[feats].to_numpy(float), data[target].to_numpy(float)
    preds = {"seasonal_naive": data["lag52"].to_numpy(float)}
    cv, models = {}, {}
    for name in ("ridge", "gbm"):
        cv[name] = _tscv(name, X[:i_val], y[:i_val])
        m_tr = _make(name, cv[name]["params"]).fit(X[:i_val], y[:i_val])          # for validation scoring
        m_tv = _make(name, cv[name]["params"]).fit(X[:i_test], y[:i_test])        # refit on train+val for test
        p = np.full(n, np.nan)
        p[:i_val] = m_tr.predict(X[:i_val])
        p[i_val:i_test] = m_tr.predict(X[i_val:i_test])
        p[i_test:] = m_tv.predict(X[i_test:])
        preds[name] = p
        models[name] = {"train_only": m_tr, "train_val": m_tv}
    rows = []
    for name, p in preds.items():
        for sp in ("train", "validation", "test"):
            mask = split == sp
            rows.append({"model": name, "split": sp, **_m(y[mask], p[mask])})
    metrics = pd.DataFrame(rows)
    val = metrics[metrics["split"] == "validation"].set_index("model")["wape"]
    base_wape = val["seasonal_naive"]
    candidates = {k: v for k, v in val.items() if k != "seasonal_naive" and not math.isnan(v)}
    best = min(candidates, key=candidates.get) if candidates else "seasonal_naive"
    if math.isnan(base_wape) or candidates.get(best, float("inf")) < base_wape:
        selected = best
        reason = (f"{MODEL_NAMES[best]} had the lowest validation error ({val[best]:.1%}) and beat the seasonal-naive "
                  f"baseline ({base_wape:.1%}).")
        if best == "gbm" and val.get("ridge", float("inf")) - val["gbm"] < 0.005:
            selected = "ridge"
            reason = ("Gradient-boosted trees were not meaningfully better than ridge regression on validation "
                      "(less than 0.5 points), so the simpler, more interpretable ridge model was kept.")
    else:
        selected = "seasonal_naive"
        reason = "No model beat the seasonal-naive baseline on the validation weeks, so the baseline is kept."

    # Out-of-sample residuals of the selected model give the interval: rolling-origin folds inside the training
    # weeks plus the validation weeks (all from fits that never saw those weeks).
    res_val = list(y[i_val:i_test] - preds[selected][i_val:i_test])
    if selected in GRIDS:
        for f in range(4):
            end = i_val - (4 - f) * 8
            if end < 30:
                continue
            mdl = _make(selected, cv[selected]["params"]).fit(X[:end], y[:end])
            res_val += list(y[end:end + 8] - mdl.predict(X[end:end + 8]))
    res_val = np.array(res_val, dtype=float)
    res_val = res_val[~np.isnan(res_val)]
    q = (float(np.quantile(res_val, 0.10)), float(np.quantile(res_val, 0.90))) if len(res_val) >= 5 else (float("nan"),) * 2
    test_res = y[i_test:] - preds[selected][i_test:]
    cover = float(np.mean((test_res >= q[0]) & (test_res <= q[1]))) if not math.isnan(q[0]) else None

    if selected == "ridge":
        rg = models["ridge"]["train_val"]
        coef = rg.named_steps["ridge"].coef_
        importance = pd.DataFrame({"feature": feats, "value": coef, "kind": "standardized coefficient"})
    elif selected == "gbm":
        pi = permutation_importance(models["gbm"]["train_only"], X[i_val:i_test], y[i_val:i_test], n_repeats=20,
                                    random_state=3, scoring="neg_mean_absolute_error")
        importance = pd.DataFrame({"feature": feats, "value": pi.importances_mean, "kind": "permutation importance (MAE increase)"})
    else:
        importance = pd.DataFrame(columns=["feature", "value", "kind"])
    importance = importance.reindex(importance["value"].abs().sort_values(ascending=False).index) if len(importance) else importance

    table = data[["week_start", target]].rename(columns={target: "actual"}).copy()
    table["split"] = split
    for k, p in preds.items():
        table[k] = p
    flabels = {**labels, **FEATURE_LABELS}
    notes = [f"Train: {int((split == 'train').sum())} weeks, validation: {val_weeks}, test: {test_weeks}. "
             f"Hyperparameters were chosen with {4}-fold time-series cross-validation inside the training weeks.",
             "The seasonal-naive baseline needs a year of history, so it has no train-period predictions."]
    lim = ["Two years of weekly data is a short history: one repeat of each season.",
           "Forecasts depend on the future inputs you assume (spend plan, promotions); they are not commitments.",
           "Intervals come from out-of-sample residuals (rolling folds and validation weeks); their real coverage on the test weeks is reported, not assumed.",
           "Feature importance shows what the model uses to predict, not what causes bookings."]
    return ForecastReport(target=target, table=table, features=feats, feature_labels=flabels, metrics=metrics,
                          selected=selected, selection_reason=reason, cv=cv, importance=importance, interval_q=q,
                          test_coverage=cover, models=models, notes=notes, limitations=lim)


def future_forecast(rep: ForecastReport, df: pd.DataFrame, weeks: int = 4, spend_multipliers: dict[str, float] | None = None,
                    promo_days: list[int] | None = None) -> pd.DataFrame:
    """Recursive forecast for the next weeks with explicit assumptions about planned inputs.

    Assumptions: weekly spend per channel = average of the last 4 full weeks x multiplier; promotion days as entered
    (default 0); holidays from the calendar; mix variables held at their last observed value.
    """
    t, _ = weekly_table(df)
    t = add_lags(t, rep.target)
    hist = t.dropna(subset=[rep.target]).reset_index(drop=True)
    spend_cols = [c for c in rep.features if c.startswith("spend_")]
    base_spend = {c: float(hist[c].tail(4).mean()) for c in spend_cols}
    mult = spend_multipliers or {}
    promo_days = promo_days or [0] * weeks
    last = hist.iloc[-1]
    hol = _holiday_dates([last["week_start"].year, last["week_start"].year + 1])
    y_hist = list(hist[rep.target].to_numpy(float))
    rows = []
    for h in range(1, weeks + 1):
        ws = last["week_start"] + timedelta(weeks=h)
        woy = ws.isocalendar()[1]
        feat = {c: base_spend[c] * mult.get(c, 1.0) for c in spend_cols}
        feat.update({"promo_days": float(promo_days[h - 1]) if h - 1 < len(promo_days) else 0.0,
                     "holiday_days": float(sum((ws + timedelta(days=i)).date() in hol for i in range(7))),
                     "trend": float(last["trend"] + h)})
        for k in (1, 2):
            feat[f"season_sin{k}"] = math.sin(2 * math.pi * k * woy / 52.18)
            feat[f"season_cos{k}"] = math.cos(2 * math.pi * k * woy / 52.18)
        feat["lag1"], feat["lag2"] = y_hist[-1], y_hist[-2]
        for col in ("returning_share", "offer_share"):
            if f"{col}_lag1" in rep.features:
                feat[f"{col}_lag1"] = float(last[col])
        if rep.selected == "seasonal_naive":
            ly = hist[hist["week_start"] == ws - timedelta(weeks=52)]
            pred = float(ly[rep.target].iloc[0]) if len(ly) else float("nan")
        else:
            x = np.array([[feat[f] for f in rep.features]])
            pred = float(rep.models[rep.selected]["train_val"].predict(x)[0])
        widen = math.sqrt(h)
        lo = pred + rep.interval_q[0] * widen
        hi = pred + rep.interval_q[1] * widen
        rows.append({"week_start": ws, "forecast": pred, "low_80": lo, "high_80": hi,
                     **{f"assumed_{c}": feat[c] for c in spend_cols}, "assumed_promo_days": feat["promo_days"],
                     "holiday_days": feat["holiday_days"]})
        y_hist.append(pred)
    return pd.DataFrame(rows)
