"""Exploratory marketing response modeling: an interpretable linear regression on weekly data.

This is NOT a validated marketing mix model. It has no adstock (carry-over), no saturation curves, no priors and no
calibration against experiments. Coefficients describe associations in the historical data, conditional on the other
inputs. They do not prove that advertising caused incremental bookings: budgets are often set in response to expected
demand, which biases spend coefficients.

Design choices
- Unit of analysis: calendar week (Monday start). Weeks with fewer than 7 days of data are dropped.
- Outcome: weekly bookings (or weekly revenue), chosen by the user.
- Allowed inputs are decided before the outcome: channel spend (in $000s), planned promotion days, holiday days,
  a linear trend and Fourier seasonality terms. Visitors, clicks, impressions, revenue, discount cost and new customers
  are blocked: they happen after spend and partly ARE the outcome (target leakage / post-treatment variables).
- Validation is chronological: the model is fitted on the earliest weeks and scored on the latest weeks it never saw,
  plus an expanding-window backtest. A random train/test split would leak future information into training.
- Standard errors are Newey-West (HAC) to allow for autocorrelated weekly residuals. p-values use a normal approximation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd

from .abtest import norm_sf

MODEL_LABEL = "Exploratory marketing response model (linear regression). Not a validated marketing mix model."

BLOCKED_FEATURES = {
    "visitors": "Happens after spend and drives bookings directly (post-treatment); it would hide spend effects.",
    "clicks": "Caused by spend; including it absorbs the effect you want to study.",
    "impressions": "Caused by spend; including it absorbs the effect you want to study.",
    "conversions": "This is the outcome (bookings). Using it as an input is target leakage.",
    "revenue": "Revenue is bookings x value; it is the outcome or derived from it (leakage).",
    "discount_cost": "Only known after bookings happen, and proportional to them (leakage).",
    "new_customers": "A subset of bookings (leakage).",
}


def _holiday_dates(years: list[int]) -> set[date]:
    from ..travel_data import us_holidays
    out: set[date] = set()
    for y in years:
        out |= set(us_holidays(y))
    return out


def _slug(s: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(s).lower()).strip("_")


def build_weekly(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """Weekly modelling table from an analytics-schema frame. Returns (table, feature_labels)."""
    d = df.copy()
    d["week_start"] = (d["date"] - pd.to_timedelta(d["date"].dt.weekday, unit="D")).dt.normalize()
    days = d.groupby("week_start")["date"].nunique()
    full_weeks = days[days == 7].index
    agg = d.groupby("week_start").agg(bookings=("conversions", "sum"), revenue=("revenue", "sum"))
    spend = d.pivot_table(index="week_start", columns="channel", values="spend", aggfunc="sum", fill_value=0.0)
    spend = spend.loc[:, spend.sum() > 0] / 1000.0
    labels: dict[str, str] = {}
    cols = {}
    for ch in spend.columns:
        name = f"spend_{_slug(ch)}"
        cols[ch] = name
        labels[name] = f"{ch} spend ($000s per week)"
    spend = spend.rename(columns=cols)
    t = agg.join(spend, how="left").fillna(0.0)
    if "promotion_active" in d.columns:
        daily_promo = d.groupby("date")["promotion_active"].max()
        promo = daily_promo.groupby((daily_promo.index - pd.to_timedelta(daily_promo.index.weekday, unit="D"))).sum()
        t["promo_days"] = promo.reindex(t.index).fillna(0.0)
        labels["promo_days"] = "Planned promotion days in the week (0-7)"
    hol = _holiday_dates(sorted(set(d["date"].dt.year)))
    t["holiday_days"] = [sum((ws + timedelta(days=i)).date() in hol for i in range(7)) for ws in t.index]
    labels["holiday_days"] = "Public holiday or Black Friday/Cyber Monday days in the week"
    t = t.loc[t.index.isin(full_weeks)].sort_index()
    t["trend"] = np.arange(len(t), dtype=float)
    labels["trend"] = "Linear trend (weeks since start)"
    woy = np.array([ws.isocalendar()[1] for ws in t.index], dtype=float)
    for k in (1, 2):
        t[f"season_sin{k}"] = np.sin(2 * math.pi * k * woy / 52.18)
        t[f"season_cos{k}"] = np.cos(2 * math.pi * k * woy / 52.18)
        labels[f"season_sin{k}"] = f"Seasonality term (sine, {k} cycle(s) per year)"
        labels[f"season_cos{k}"] = f"Seasonality term (cosine, {k} cycle(s) per year)"
    return t.reset_index(), labels


def allowed_features(table: pd.DataFrame) -> list[str]:
    return [c for c in table.columns if c.startswith("spend_") or c in
            {"promo_days", "holiday_days", "trend", "season_sin1", "season_cos1", "season_sin2", "season_cos2"}]


def check_features(features: list[str]) -> list[str]:
    """Reasons a requested feature is not allowed (empty list = fine)."""
    problems = []
    for f in features:
        base = f.lower()
        for blocked, why in BLOCKED_FEATURES.items():
            if base == blocked or base.startswith(blocked):
                problems.append(f"'{f}' is blocked: {why}")
    return problems


@dataclass
class OLSFit:
    features: list[str]
    beta: np.ndarray
    se: np.ndarray
    fitted: np.ndarray
    residuals: np.ndarray
    r2: float
    adj_r2: float
    n: int


def _design(table: pd.DataFrame, features: list[str]) -> np.ndarray:
    return np.column_stack([np.ones(len(table))] + [table[f].to_numpy(dtype=float) for f in features])


def fit_ols(table: pd.DataFrame, features: list[str], outcome: str, hac_lags: int | None = None) -> OLSFit:
    X = _design(table, features)
    y = table[outcome].to_numpy(dtype=float)
    n, p = X.shape
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    fitted = X @ beta
    resid = y - fitted
    xtx_inv = np.linalg.pinv(X.T @ X)
    lags = hac_lags if hac_lags is not None else max(1, int(math.floor(4 * (n / 100) ** (2 / 9))))
    xu = X * resid[:, None]
    s = xu.T @ xu
    for lag in range(1, lags + 1):
        w = 1 - lag / (lags + 1)
        g = xu[lag:].T @ xu[:-lag]
        s += w * (g + g.T)
    cov = xtx_inv @ s @ xtx_inv * (n / max(n - p, 1))
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    ss_tot = float(((y - y.mean()) ** 2).sum())
    ss_res = float((resid ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot else float("nan")
    adj = 1 - (1 - r2) * (n - 1) / (n - p) if n > p else float("nan")
    return OLSFit(features, beta, se, fitted, resid, r2, adj, n)


def predict(fit: OLSFit, table: pd.DataFrame) -> np.ndarray:
    return _design(table, fit.features) @ fit.beta


def metrics(y: np.ndarray, yhat: np.ndarray) -> dict[str, float | None]:
    err = y - yhat
    nz = y != 0
    ss_tot = float(((y - y.mean()) ** 2).sum())
    return {
        "mae": float(np.abs(err).mean()), "rmse": float(np.sqrt((err ** 2).mean())),
        "mape": float(np.abs(err[nz] / y[nz]).mean()) if nz.any() else None,
        "r2": 1 - float((err ** 2).sum()) / ss_tot if ss_tot else None,
    }


def vif(table: pd.DataFrame, features: list[str]) -> dict[str, float | None]:
    out = {}
    for f in features:
        others = [o for o in features if o != f]
        if not others:
            out[f] = 1.0
            continue
        X = _design(table, others)
        y = table[f].to_numpy(dtype=float)
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        res = y - X @ beta
        ss_tot = float(((y - y.mean()) ** 2).sum())
        r2 = 1 - float((res ** 2).sum()) / ss_tot if ss_tot else 1.0
        out[f] = None if r2 >= 0.9999 else 1 / (1 - r2)
    return out


def durbin_watson(resid: np.ndarray) -> float | None:
    denom = float((resid ** 2).sum())
    return float((np.diff(resid) ** 2).sum()) / denom if denom else None


@dataclass
class ModelReport:
    outcome: str
    features: list[str]
    labels: dict[str, str]
    n_train: int
    n_test: int
    train_period: tuple[str, str]
    test_period: tuple[str, str]
    coefficients: pd.DataFrame
    train_metrics: dict
    test_metrics: dict
    baselines: dict
    backtest: pd.DataFrame
    diagnostics: dict
    predictions: pd.DataFrame
    warnings: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


LIMITATIONS = [
    "Exploratory response model, not a marketing mix model: no adstock, saturation, priors or experiment calibration.",
    "Coefficients are associations conditional on the other inputs. They do not prove incremental advertising impact.",
    "Budgets often follow expected demand (reverse causality), which can inflate spend coefficients.",
    "Linear and additive: it assumes each extra $1,000 has the same association at every spend level.",
    "Unmeasured factors (prices, competitor activity, macro conditions, itinerary availability) are not in the model.",
    "Observational data: coefficients are associations, not causal effects.",
]


def run_model(table: pd.DataFrame, features: list[str], outcome: str = "bookings", test_fraction: float = 0.2,
              folds: int = 4, horizon: int = 8, labels: dict[str, str] | None = None) -> ModelReport:
    labels = labels or {}
    problems = check_features(features)
    if problems:
        raise ValueError(" ".join(problems))
    unknown = [f for f in features if f not in table.columns]
    if unknown:
        raise ValueError(f"Unknown feature(s): {', '.join(unknown)}.")
    if not features:
        raise ValueError("Choose at least one input.")
    if outcome not in {"bookings", "revenue"}:
        raise ValueError("Outcome must be 'bookings' or 'revenue'.")
    n = len(table)
    n_test = max(4, int(round(n * test_fraction)))
    n_train = n - n_test
    p = len(features) + 1
    if n_train < max(20, p + 10):
        raise ValueError(f"Not enough weeks to fit {len(features)} input(s) honestly: {n_train} training weeks, need at "
                         f"least {max(20, p + 10)}. Use fewer inputs or more data.")
    constant = [f for f in features if table[f].iloc[:n_train].std() == 0]
    if constant:
        raise ValueError(f"These inputs do not vary in the training weeks, so they cannot be estimated: {', '.join(constant)}.")
    train, test = table.iloc[:n_train], table.iloc[n_train:]
    fit = fit_ols(train, features, outcome)
    yhat_test = predict(fit, test)
    y_test = test[outcome].to_numpy(dtype=float)
    test_m = metrics(y_test, yhat_test)
    train_m = metrics(train[outcome].to_numpy(dtype=float), fit.fitted)

    # Baselines: training mean, and seasonal naive (same week 52 weeks earlier) where that week exists.
    baselines = {"train_mean": metrics(y_test, np.full(len(y_test), float(train[outcome].mean())))}
    lookup = dict(zip(table["week_start"], table[outcome]))
    sn = [lookup.get(ws - pd.Timedelta(weeks=52)) for ws in test["week_start"]]
    if all(v is not None for v in sn):
        baselines["seasonal_naive"] = metrics(y_test, np.array(sn, dtype=float))
    else:
        baselines["seasonal_naive"] = None

    # Expanding-window backtest over the last folds*horizon weeks.
    rows = []
    for k in range(folds):
        cut = n - (folds - k) * horizon
        if cut < max(20, p + 10):
            continue
        tr, te = table.iloc[:cut], table.iloc[cut:cut + horizon]
        if te.empty or any(tr[f].std() == 0 for f in features):
            continue
        f_k = fit_ols(tr, features, outcome)
        m = metrics(te[outcome].to_numpy(dtype=float), predict(f_k, te))
        rows.append({"fold": k + 1, "train_weeks": len(tr), "test_start": te["week_start"].iloc[0].date().isoformat(),
                     "test_end": te["week_start"].iloc[-1].date().isoformat(), **m})
    backtest = pd.DataFrame(rows)

    names = ["intercept"] + features
    sd_y = float(train[outcome].std())
    coef_rows = []
    for name, b, s in zip(names, fit.beta, fit.se):
        z = b / s if s > 0 else None
        sd_x = float(train[name].std()) if name != "intercept" else None
        coef_rows.append({"input": name, "label": "Intercept" if name == "intercept" else labels.get(name, name.replace("_", " ")),
                          "coefficient": float(b), "std_error_hac": float(s), "ci_low": float(b - 1.96 * s),
                          "ci_high": float(b + 1.96 * s), "p_value_approx": None if z is None else 2 * norm_sf(abs(z)),
                          "standardized": (float(b) * sd_x / sd_y) if (sd_x and sd_y) else None})
    coefs = pd.DataFrame(coef_rows)

    v = vif(train, features)
    dw = durbin_watson(fit.residuals)
    warnings: list[str] = []
    high_vif = [f for f, x in v.items() if x is None or x > 10]
    if high_vif:
        warnings.append("High multicollinearity (VIF > 10) for: " + ", ".join(high_vif) +
                        ". Their individual coefficients are unstable; interpret them jointly or drop one.")
    if dw is not None and (dw < 1.5 or dw > 2.5):
        warnings.append(f"Durbin-Watson = {dw:.2f}: residuals are autocorrelated, so the model misses some week-to-week "
                        "structure. HAC standard errors partly account for this.")
    sn_b = baselines.get("seasonal_naive")
    if sn_b and test_m["mae"] >= sn_b["mae"]:
        warnings.append("On the holdout weeks the model is no more accurate than simply repeating last year's value for "
                        "the same week. Do not use it for planning.")
    if test_m["r2"] is not None and train_m["r2"] is not None and train_m["r2"] - test_m["r2"] > 0.3:
        warnings.append("Large gap between training and holdout fit: the model may be overfitting.")
    neg_spend = [c for c in features if c.startswith("spend_") and
                 coefs.loc[coefs["input"] == c, "coefficient"].iloc[0] < 0]
    if neg_spend:
        warnings.append("Negative spend coefficients (" + ", ".join(neg_spend) + ") are a common sign of confounding "
                        "or collinearity, not evidence that advertising reduces bookings.")

    preds = pd.DataFrame({"week_start": table["week_start"], "actual": table[outcome].astype(float),
                          "predicted": np.concatenate([fit.fitted, yhat_test]),
                          "set": ["train"] * n_train + ["test"] * n_test})
    diagnostics = {"durbin_watson": dw, "vif": v, "residual_mean": float(fit.residuals.mean()),
                   "residual_std": float(fit.residuals.std()), "train_residuals": fit.residuals.tolist(),
                   "train_fitted": fit.fitted.tolist(), "adj_r2": fit.adj_r2}
    fmt = lambda s: s.iloc[0]["week_start"].date().isoformat()  # noqa: E731
    return ModelReport(outcome, features, labels, n_train, n_test,
                       (fmt(train), train["week_start"].iloc[-1].date().isoformat()),
                       (fmt(test), test["week_start"].iloc[-1].date().isoformat()),
                       coefs, train_m, test_m, baselines, backtest, diagnostics, preds, warnings, list(LIMITATIONS))

