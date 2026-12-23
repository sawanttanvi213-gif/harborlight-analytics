"""Educational marketing mix model (MMM) prototype on synthetic weekly data.

What it is: a regularized regression of weekly bookings on transformed media spend (geometric adstock for carryover,
Hill saturation for diminishing returns) plus trend, seasonality, holidays, promotions and an external price control.
Media coefficients are constrained to be non-negative. Transformation parameters are chosen by time-series
cross-validation on the training period only; the last weeks are held out for an honest out-of-sample check.

What it is not: a causal attribution system. Without an identification strategy (randomized geo tests, holdouts or
strong priors from experiments), the estimated contributions are model-based associations. On real data they must be
calibrated against experiments before they guide spend.

Pure functions; no Streamlit or AI imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from ..travel_mmm import CHANNEL_LABELS, adstock, hill

MODEL_LABEL = "Educational MMM prototype"
THETA_GRID = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]
K_MULTIPLIERS = [0.75, 1.0, 1.5, 2.0]          # half-saturation below 75% of average spend is treated as implausible
S_GRID = [1.0, 1.5]
ALPHA_GRID = [0.003, 0.01, 0.03, 0.1, 0.3]
LIMITATIONS = [
    "Educational prototype: associations under modelling assumptions, not causal proof.",
    "Contributions and incremental ROAS are model-based estimates. Without experiments or another identification "
    "strategy they are associations, not proven causal incrementality.",
    "Adstock and saturation parameters are chosen from a grid by cross-validation; nearby values fit almost as well, "
    "so the parameter-sensitivity table matters as much as the point estimate.",
    "Channels are assumed to act independently (no interaction effects, no halo from brand to performance media).",
    "Spend outside the historically observed range is extrapolation; response curves are least reliable there.",
    "Real MMM work adds more history, more controls (pricing, distribution, competitor activity), priors from "
    "experiments and calibration against lift tests.",
]


def channels_in(df: pd.DataFrame) -> list[str]:
    return [c[len("spend_"):] for c in df.columns if c.startswith("spend_")]


def control_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Non-media controls known in advance (no leakage): trend, seasonality, holidays, promotions, price index."""
    t = np.arange(len(df), dtype=float)
    out = pd.DataFrame(index=df.index)
    out["trend"] = t / 52.0
    doy = pd.to_datetime(df["week_start"]).dt.dayofyear.to_numpy() + 3   # mid-week
    for k in (1, 2):
        out[f"season_sin{k}"] = np.sin(2 * np.pi * k * doy / 365.25)
        out[f"season_cos{k}"] = np.cos(2 * np.pi * k * doy / 365.25)
    if "promo_days" in df:
        out["promo_days"] = df["promo_days"].astype(float).to_numpy()
    if "holiday_days" in df:
        out["holiday_week"] = (df["holiday_days"].astype(float) > 0).astype(float).to_numpy()
    if "competitor_price_index" in df:
        out["log_price_index"] = np.log(df["competitor_price_index"].astype(float).to_numpy())
    return out


def media_feature(spend_k: np.ndarray, theta: float, K: float, s: float) -> np.ndarray:
    return hill(adstock(spend_k, theta), K, s)


@dataclass
class Fit:
    intercept: float
    media_coef: dict[str, float]
    control_coef: dict[str, float]
    control_mean: dict[str, float]
    control_scale: dict[str, float]


def _design(media: dict[str, np.ndarray], controls: pd.DataFrame, mean: pd.Series, scale: pd.Series):
    z = ((controls - mean) / scale).to_numpy()
    m = np.column_stack([media[c] for c in media]) if media else np.empty((len(controls), 0))
    return m, z


def fit_nn_ridge(media: dict[str, np.ndarray], controls: pd.DataFrame, y: np.ndarray, alpha: float,
                 idx: np.ndarray | None = None) -> Fit:
    """Ridge with non-negative media coefficients (controls and intercept free), solved exactly with NNLS.

    Free columns are split into positive and negative parts. The ridge penalty is applied through augmented rows to
    media and (standardized) control coefficients, not to the intercept.
    """
    idx = np.arange(len(y)) if idx is None else idx
    ctrl = controls.iloc[idx]
    mean, scale = ctrl.mean(), ctrl.std(ddof=0).replace(0, 1.0)
    m, z = _design({c: v[idx] for c, v in media.items()}, ctrl, mean, scale)
    # Penalize standardized media coefficients too, otherwise small-variance channels are over-shrunk.
    m_scale = m.std(axis=0) if m.size else np.ones(0)
    m_scale = np.where(m_scale > 1e-12, m_scale, 1.0)
    m = m / m_scale
    n = len(idx)
    ones = np.ones((n, 1))
    X = np.hstack([m, z, -z, ones, -ones])
    k_m, k_z = m.shape[1], z.shape[1]
    pen = np.zeros((k_m + 2 * k_z + 2, X.shape[1]))
    for j in range(k_m + 2 * k_z):
        pen[j, j] = np.sqrt(alpha * n)
    A = np.vstack([X, pen])
    b = np.concatenate([y[idx], np.zeros(pen.shape[0])])
    w, _ = nnls(A, b, maxiter=5000)
    mc = w[:k_m] / m_scale
    cc = w[k_m:k_m + k_z] - w[k_m + k_z:k_m + 2 * k_z]
    intercept = w[-2] - w[-1]
    return Fit(intercept=float(intercept), media_coef=dict(zip(media, map(float, mc))),
               control_coef=dict(zip(controls.columns, map(float, cc))),
               control_mean=mean.to_dict(), control_scale=scale.to_dict())


def predict_parts(fit: Fit, media: dict[str, np.ndarray], controls: pd.DataFrame) -> tuple[np.ndarray, dict[str, np.ndarray], np.ndarray]:
    """Return (fitted, media contributions by channel, baseline) for every row."""
    z = (controls - pd.Series(fit.control_mean)) / pd.Series(fit.control_scale)
    base = fit.intercept + z.to_numpy() @ np.array([fit.control_coef[c] for c in controls.columns])
    contrib = {c: fit.media_coef[c] * media[c] for c in media}
    fitted = base + sum(contrib.values()) if contrib else base
    return fitted, contrib, base


def _metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    err = y - p
    denom = np.abs(y).sum()
    ss_tot = ((y - y.mean()) ** 2).sum()
    return {"mae": float(np.abs(err).mean()), "rmse": float(np.sqrt((err ** 2).mean())),
            "wape": float(np.abs(err).sum() / denom) if denom else float("nan"),
            "mape": float(np.mean(np.abs(err) / np.where(y == 0, np.nan, np.abs(y)))),
            "r2": float(1 - (err ** 2).sum() / ss_tot) if ss_tot else float("nan")}


def _cv_rmse(spend_k: dict[str, np.ndarray], params: dict[str, tuple], controls: pd.DataFrame, y: np.ndarray,
             alpha: float, n_train: int, folds: int = 3, horizon: int = 13) -> float:
    media = {c: media_feature(spend_k[c], *params[c]) for c in spend_k}
    errs = []
    for f in range(folds):
        end = n_train - (folds - f) * horizon
        if end < 52:
            continue
        fit = fit_nn_ridge(media, controls, y, alpha, np.arange(end))
        vi = np.arange(end, min(end + horizon, n_train))
        p, _, _ = predict_parts(fit, {c: v[vi] for c, v in media.items()}, controls.iloc[vi])
        errs.append(np.mean((y[vi] - p) ** 2))
    return float(np.sqrt(np.mean(errs))) if errs else float("inf")


def select_parameters(spend_k: dict[str, np.ndarray], controls: pd.DataFrame, y: np.ndarray, n_train: int,
                      sweeps: int = 2) -> tuple[dict[str, tuple], float, float]:
    """Coordinate search over (theta, K, s) per channel, then alpha, using CV on the training weeks only."""
    ref = {c: float(np.mean(v[:n_train][v[:n_train] > 0])) if (v[:n_train] > 0).any() else 1.0 for c, v in spend_k.items()}
    params = {c: (0.3, ref[c], 1.0) for c in spend_k}
    alpha = 0.01
    best = _cv_rmse(spend_k, params, controls, y, alpha, n_train)
    for _ in range(sweeps):
        for c in spend_k:
            for th in THETA_GRID:
                for km in K_MULTIPLIERS:
                    for s in S_GRID:
                        trial = {**params, c: (th, ref[c] * km, s)}
                        score = _cv_rmse(spend_k, trial, controls, y, alpha, n_train)
                        if score < best - 1e-9:
                            best, params = score, trial
        for a in ALPHA_GRID:
            score = _cv_rmse(spend_k, params, controls, y, a, n_train)
            if score < best - 1e-9:
                best, alpha = score, a
    return params, alpha, best


def vif_table(X: pd.DataFrame) -> dict[str, float]:
    out = {}
    for col in X.columns:
        others = X.drop(columns=col)
        A = np.column_stack([np.ones(len(X)), others.to_numpy()])
        coef, *_ = np.linalg.lstsq(A, X[col].to_numpy(), rcond=None)
        resid = X[col].to_numpy() - A @ coef
        ss = ((X[col] - X[col].mean()) ** 2).sum()
        r2 = 1 - (resid ** 2).sum() / ss if ss else 0.0
        out[col] = float(1 / (1 - r2)) if r2 < 1 else float("inf")
    return out


@dataclass
class MMMResult:
    weeks: pd.Series
    channels: list[str]
    params: dict[str, tuple]           # channel -> (theta, K in $000, s)
    alpha: float
    fit: Fit
    y: np.ndarray
    fitted: np.ndarray
    baseline: np.ndarray
    contributions: dict[str, np.ndarray]
    spend_k: dict[str, np.ndarray]
    n_train: int
    train_metrics: dict
    test_metrics: dict
    naive_test_metrics: dict
    avg_booking_value: float
    roas: pd.DataFrame
    vif: dict[str, float]
    corr: pd.DataFrame
    durbin_watson: float
    bootstrap: pd.DataFrame
    sensitivity: pd.DataFrame
    gate: dict
    notes: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=lambda: list(LIMITATIONS))

    @property
    def label(self) -> str:
        return MODEL_LABEL

    def response(self, channel: str, weekly_spend_dollars: np.ndarray | float) -> np.ndarray:
        """Steady-state weekly bookings from a channel at a constant weekly spend (normalized adstock -> same level)."""
        th, K, s = self.params[channel]
        x = np.asarray(weekly_spend_dollars, dtype=float) / 1000.0
        return self.fit.media_coef[channel] * hill(x, K, s)

    def marginal_bookings_per_dollar(self, channel: str, weekly_spend_dollars: float, step: float = 50.0) -> float:
        a = float(self.response(channel, max(weekly_spend_dollars - step, 0)))
        b = float(self.response(channel, weekly_spend_dollars + step))
        return (b - a) / (2 * step if weekly_spend_dollars >= step else weekly_spend_dollars + step)

    def observed_range(self, channel: str) -> tuple[float, float]:
        v = self.spend_k[channel] * 1000
        nz = v[v > 0]
        return (float(nz.min()) if len(nz) else 0.0, float(v.max()))

    def current_spend(self, channel: str, weeks: int = 13) -> float:
        return float(np.mean(self.spend_k[channel][-weeks:]) * 1000)

    def decomposition_table(self, last_weeks: int = 52) -> pd.DataFrame:
        sl = slice(len(self.y) - last_weeks, len(self.y))
        rows = [{"component": "Baseline (trend, season, holidays, promotions, price)", "bookings": float(self.baseline[sl].sum())}]
        for c in self.channels:
            rows.append({"component": CHANNEL_LABELS.get(c, c), "bookings": float(self.contributions[c][sl].sum())})
        t = pd.DataFrame(rows)
        t["share"] = t["bookings"] / t["bookings"].sum()
        return t


def _roas_table(res_parts: dict, spend_k: dict[str, np.ndarray], abv: float, last: int,
                observed_roas: dict[str, float] | None, truth: dict[str, float] | None,
                marg: dict[str, float]) -> pd.DataFrame:
    rows = []
    for c, contrib in res_parts.items():
        sp = spend_k[c][-last:].sum() * 1000
        inc_rev = contrib[-last:].sum() * abv
        rows.append({"channel": CHANNEL_LABELS.get(c, c), "key": c, "spend": sp, "modeled_bookings": contrib[-last:].sum(),
                     "modeled_incremental_revenue": inc_rev,
                     "incremental_roas": inc_rev / sp if sp else None,
                     "marginal_roas": marg.get(c),
                     "observed_roas_last_touch": (observed_roas or {}).get(c),
                     "true_incremental_roas": (truth or {}).get(c)})
    return pd.DataFrame(rows)


def run_mmm(df: pd.DataFrame, test_weeks: int = 26, observed_roas: dict[str, float] | None = None,
            truth: pd.DataFrame | None = None, bootstrap_reps: int = 150, seed: int = 7,
            fixed_params: dict[str, tuple] | None = None, roas_weeks: int = 52) -> MMMResult:
    df = df.sort_values("week_start").reset_index(drop=True)
    chans = channels_in(df)
    if len(df) < 104:
        raise ValueError(f"An MMM needs at least two years of weekly data to separate seasonality from media; "
                         f"this series has {len(df)} weeks.")
    if not chans:
        raise ValueError("No spend_<channel> columns found.")
    y = df["bookings"].astype(float).to_numpy()
    spend_k = {c: df[f"spend_{c}"].astype(float).to_numpy() / 1000.0 for c in chans}
    for c, v in spend_k.items():
        if (v < 0).any():
            raise ValueError(f"Negative spend in {c}.")
    controls = control_matrix(df)
    n_train = len(df) - test_weeks
    if fixed_params is None:
        params, alpha, _ = select_parameters(spend_k, controls, y, n_train)
    else:
        params, alpha = fixed_params, 0.01
    media = {c: media_feature(spend_k[c], *params[c]) for c in chans}
    fit = fit_nn_ridge(media, controls, y, alpha, np.arange(n_train))
    fitted, contrib, base = predict_parts(fit, media, controls)
    train_m = _metrics(y[:n_train], fitted[:n_train])
    test_m = _metrics(y[n_train:], fitted[n_train:])
    naive = np.concatenate([np.full(52, np.nan), y[:-52]])
    naive_m = _metrics(y[n_train:], naive[n_train:])
    abv = float(df["revenue"].sum() / df["bookings"].sum()) if "revenue" in df and df["bookings"].sum() else 1.0

    # Final model for reporting is refit on all weeks with the selected transforms (standard practice once validated).
    fit_all = fit_nn_ridge(media, controls, y, alpha)
    fitted_all, contrib_all, base_all = predict_parts(fit_all, media, controls)
    resid = y - fitted_all
    dw = float(np.sum(np.diff(resid) ** 2) / np.sum(resid ** 2))
    media_df = pd.DataFrame(media)
    vif = vif_table(pd.concat([media_df, controls.drop(columns=[c for c in controls if c.startswith("season")])], axis=1))
    corr = pd.DataFrame({CHANNEL_LABELS.get(c, c): spend_k[c] for c in chans}).corr()

    tmp = MMMResult(weeks=df["week_start"], channels=chans, params=params, alpha=alpha, fit=fit_all, y=y,
                    fitted=fitted_all, baseline=base_all, contributions=contrib_all, spend_k=spend_k, n_train=n_train,
                    train_metrics=train_m, test_metrics=test_m, naive_test_metrics=naive_m, avg_booking_value=abv,
                    roas=pd.DataFrame(), vif=vif, corr=corr, durbin_watson=dw, bootstrap=pd.DataFrame(),
                    sensitivity=pd.DataFrame(), gate={})
    marg = {c: tmp.marginal_bookings_per_dollar(c, tmp.current_spend(c)) * abv for c in chans}
    true_roas = None
    if truth is not None:
        tr = truth.sort_values("week_start").reset_index(drop=True)
        true_roas = {c: tr[f"true_contrib_{c}"].to_numpy()[-roas_weeks:].sum() * abv / (spend_k[c][-roas_weeks:].sum() * 1000)
                     for c in chans if f"true_contrib_{c}" in tr and spend_k[c][-roas_weeks:].sum() > 0}
    roas = _roas_table(contrib_all, spend_k, abv, roas_weeks, observed_roas, true_roas, marg)

    # Uncertainty: moving-block bootstrap of residuals with transforms held fixed.
    rng = np.random.default_rng(seed)
    block, n = 8, len(y)
    boots = []
    for _ in range(bootstrap_reps):
        starts = rng.integers(0, n - block, size=n // block + 1)
        e = np.concatenate([resid[s:s + block] for s in starts])[:n]
        yb = fitted_all + e
        fb = fit_nn_ridge(media, controls, yb, alpha)
        row = {}
        for c in chans:
            sp = spend_k[c][-roas_weeks:].sum() * 1000
            row[c] = (fb.media_coef[c] * media[c][-roas_weeks:]).sum() * abv / sp if sp else np.nan
        boots.append(row)
    bt = pd.DataFrame(boots)
    bootstrap = pd.DataFrame({"channel": [CHANNEL_LABELS.get(c, c) for c in chans],
                              "iroas_p05": [bt[c].quantile(0.05) for c in chans],
                              "iroas_p50": [bt[c].quantile(0.50) for c in chans],
                              "iroas_p95": [bt[c].quantile(0.95) for c in chans]})

    # Parameter sensitivity: refit with neighbouring transforms for one channel at a time.
    sens = []
    for c in chans:
        th, K, s = params[c]
        vals = []
        for th2 in {max(0.0, th - 0.1), th, min(0.9, th + 0.1)}:
            for K2 in (K * 0.75, K, K * 1.25):
                p2 = {**params, c: (th2, K2, s)}
                m2 = {cc: media_feature(spend_k[cc], *p2[cc]) for cc in chans}
                f2 = fit_nn_ridge(m2, controls, y, alpha)
                sp = spend_k[c][-roas_weeks:].sum() * 1000
                vals.append((f2.media_coef[c] * m2[c][-roas_weeks:]).sum() * abv / sp if sp else np.nan)
        sens.append({"channel": CHANNEL_LABELS.get(c, c), "iroas_min": float(np.nanmin(vals)),
                     "iroas_max": float(np.nanmax(vals))})
    sensitivity = pd.DataFrame(sens)

    issues = []
    if not test_m["wape"] < naive_m["wape"]:
        issues.append("Out-of-sample error is not better than the same-week-last-year baseline.")
    if test_m["r2"] < 0.5:
        issues.append("Out-of-sample R squared is below 0.5.")
    zero = [CHANNEL_LABELS.get(c, c) for c in chans if fit_all.media_coef[c] <= 1e-9]
    if zero:
        issues.append(f"No measurable response for: {', '.join(zero)} (coefficient at zero).")
    high_vif = [k for k, v in vif.items() if k in chans and v > 10]
    if high_vif:
        issues.append(f"High multicollinearity (VIF > 10) for: {', '.join(high_vif)}.")
    gate = {"passed": not issues, "issues": issues}
    notes = [f"Selected by time-series cross-validation on the first {n_train} weeks; the last {test_weeks} weeks were "
             f"never used to choose parameters.",
             "Reported contributions use the model refit on all weeks with the selected transforms."]
    return MMMResult(weeks=df["week_start"], channels=chans, params=params, alpha=alpha, fit=fit_all, y=y,
                     fitted=fitted_all, baseline=base_all, contributions=contrib_all, spend_k=spend_k, n_train=n_train,
                     train_metrics=train_m, test_metrics=test_m, naive_test_metrics=naive_m, avg_booking_value=abv,
                     roas=roas, vif=vif, corr=corr, durbin_watson=dw, bootstrap=bootstrap, sensitivity=sensitivity,
                     gate=gate, notes=notes)


def holdout_predictions(res: MMMResult, df: pd.DataFrame) -> np.ndarray:
    """Predictions from the train-only fit (for the actual-vs-modeled chart's holdout section)."""
    controls = control_matrix(df.sort_values("week_start").reset_index(drop=True))
    media = {c: media_feature(res.spend_k[c], *res.params[c]) for c in res.channels}
    fit = fit_nn_ridge(media, controls, res.y, res.alpha, np.arange(res.n_train))
    p, _, _ = predict_parts(fit, media, controls)
    return p


def observed_roas_from_campaign(camp: pd.DataFrame) -> dict[str, float]:
    """Last-touch observed ROAS by paid channel from the transactional file (revenue credited / spend)."""
    key = {"Paid Search": "paid_search", "Paid Social": "paid_social", "Display": "display", "Affiliate": "affiliate"}
    g = camp.groupby("channel")[["revenue", "spend"]].sum()
    return {key[ch]: float(r["revenue"] / r["spend"]) for ch, r in g.iterrows() if ch in key and r["spend"] > 0}
