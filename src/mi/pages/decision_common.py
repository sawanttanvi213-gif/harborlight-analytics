"""Cached calculations shared by the Executive Overview and Decision Lab pages (one source of truth)."""

from __future__ import annotations

import streamlit as st

from ..analytics import mmm as mmm_mod
from ..analytics.bundle import compute_decision_pack
from .. import travel_mmm


def stamp(repo, brand_id: str) -> tuple:
    """Changes whenever the brand's data or decisions change, so cached results are rebuilt."""
    return (tuple(d["id"] for d in repo.list_perf_datasets(brand_id)),
            tuple(d["id"] for d in repo.list_analytics_datasets(brand_id)),
            tuple((r["id"], r["decision"]) for r in repo.list_experiment_results(brand_id)))


@st.cache_resource(show_spinner=False, max_entries=4)
def mmm_result(seed: int = travel_mmm.MMM_SEED):
    """Educational MMM on the synthetic 156-week series (about 25 seconds the first time, then cached)."""
    data = travel_mmm.read_mmm()
    _, truth = travel_mmm.generate(seed)
    return mmm_mod.run_mmm(data, truth=truth), data


@st.cache_resource(show_spinner=False, max_entries=8)
def decision_pack(_repo, brand_id: str, window: tuple | None, data_stamp: tuple, with_mmm: bool):
    res = mmm_result()[0] if with_mmm else None
    return compute_decision_pack(_repo, brand_id, window, mmm_result=res)


def is_travel(brand: dict | None) -> bool:
    return bool(brand) and brand.get("measurement_profile") == "travel"


def get_pack(ctx, label: str = "Calculating from the source data"):
    from ..ui.components import loading_skeleton
    bid = ctx.brand["id"]
    window = st.session_state.get(f"ga_window_{bid}")
    with loading_skeleton(label + " (first run takes up to a minute, then it is cached)", blocks=2):
        return decision_pack(ctx.repo, bid, window, stamp(ctx.repo, bid), is_travel(ctx.brand))


def money(v, digits: int = 0) -> str:
    if v is None:
        return "n/a"
    return f"-${abs(v):,.{digits}f}" if v < 0 else f"${v:,.{digits}f}"


def money_short(v) -> str:
    if v is None:
        return "n/a"
    a = abs(v)
    s = f"${a / 1e6:,.2f}M" if a >= 1e6 else (f"${a / 1e3:,.1f}k" if a >= 1e3 else f"${a:,.0f}")
    return "-" + s if v < 0 else s


LABEL_HTML = {
    "observed": ("real", "Observed"),
    "projected": ("warn", "Projected (assumption based)"),
    "assumption": ("demo", "Assumption"),
    "modeled": ("warn", "Modeled (educational)"),
}


def label(kind: str) -> str:
    from ..ui.components import badge
    k, text = LABEL_HTML[kind]
    return badge(k, text)
