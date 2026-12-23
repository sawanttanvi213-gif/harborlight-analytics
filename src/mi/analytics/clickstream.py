"""Session-level clickstream: page paths, time on page (dwell) and exits. Descriptive only; no AI.

Validation follows the project policy: structural problems block the file; problems inside a session exclude that
whole session (a session with a gap or a contradiction cannot be read as a path) and are reported with counts.
An exit is the last page observed in a session. It says where the visitor left, never why.
"""

from __future__ import annotations

import pandas as pd

from .datasets import JOURNEY_STAGES
from .kpis import safe_div
from .validation import ValidationReport, _norm_col, read_csv_text

REQUIRED = ["session_id", "date", "channel", "customer_type", "page", "event_index", "dwell_seconds"]
OPTIONAL = ["campaign_id", "offer_type", "data_label"]
SESSION_ATTRS = ["date", "channel", "customer_type", "campaign_id", "offer_type"]
MAX_EVENTS = 300_000
STAGE_LABELS = {"landing_page": "Landing page", "browse_itineraries": "Browse itineraries",
                "compare_cabins": "Compare cabins", "review_offer": "Review offer", "start_booking": "Start booking",
                "complete_booking": "Complete booking"}
FINAL = JOURNEY_STAGES[-1]


def validate_clickstream(text: str) -> tuple[pd.DataFrame | None, ValidationReport]:
    rep = ValidationReport()
    try:
        raw = read_csv_text(text)
    except Exception as exc:  # noqa: BLE001
        rep.errors.append(f"The file could not be read as CSV ({type(exc).__name__}).")
        return None, rep
    raw.columns = [_norm_col(c) for c in raw.columns]
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        rep.errors.append("Missing required column(s): " + ", ".join(missing) + ".")
        return None, rep
    if raw.empty or len(raw) > MAX_EVENTS:
        rep.errors.append(f"Use between 1 and {MAX_EVENTS:,} page-view rows.")
        return None, rep
    rep.rows_in = len(raw)
    present = [c for c in OPTIONAL if c in raw.columns]
    rep.optional_columns_present = present
    df = raw[REQUIRED + present].copy()
    for c in df.columns:
        df[c] = df[c].astype(str).str.strip()
    bad = pd.Series(False, index=df.index)

    def flag(mask: pd.Series, why: str) -> None:
        nonlocal bad
        mask = mask.reindex(df.index, fill_value=False).astype(bool)
        if mask.any():
            sessions = df.loc[mask, "session_id"].unique()
            rep.warnings.append(f"{len(sessions)} session(s) excluded: {why}.")
            bad |= df["session_id"].isin(sessions)

    flag(df[["session_id", "date", "channel", "customer_type", "page"]].eq("").any(axis=1), "blank required value")
    df["date"] = pd.to_datetime(df["date"], errors="coerce", format="mixed")
    flag(df["date"].isna(), "unreadable date")
    flag(~df["page"].isin(JOURNEY_STAGES), "page not one of " + ", ".join(JOURNEY_STAGES))
    for c in ("event_index", "dwell_seconds"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
        flag(df[c].isna() | (df[c] < 0), f"{c} missing or negative")
    flag((df["event_index"] % 1 != 0) | (df["event_index"] < 1), "event_index must be a positive whole number")
    flag(df.duplicated(["session_id", "event_index"], keep=False), "duplicate event_index in a session")
    ok = df[~bad]
    g = ok.groupby("session_id")["event_index"].agg(["min", "max", "size"])
    gap = g.index[(g["min"] != 1) | (g["max"] != g["size"])]
    flag(df["session_id"].isin(gap), "event_index not contiguous from 1")
    attrs = [c for c in SESSION_ATTRS if c in df.columns]
    varying = ok.groupby("session_id")[attrs].nunique().gt(1).any(axis=1)
    flag(df["session_id"].isin(varying[varying].index), "session attributes change within the session")
    ok = df[~bad]
    last = ok.groupby("session_id")["event_index"].transform("max")
    flag((ok["page"] == FINAL) & (ok["event_index"] != last), "booking completion is not the final event")

    out = df[~bad].copy()
    out["event_index"] = out["event_index"].astype(int)
    rep.rows_used = len(out)
    rep.rows_excluded = rep.rows_in - rep.rows_used
    if out.empty:
        rep.errors.append("No valid sessions remain after validation.")
        return None, rep
    return out.sort_values(["session_id", "event_index"]).reset_index(drop=True), rep


def sessions_table(df: pd.DataFrame) -> pd.DataFrame:
    o = df.sort_values(["session_id", "event_index"])
    s = o.groupby("session_id").agg(path=("page", lambda x: " > ".join(STAGE_LABELS[p] for p in x)),
                                    last_page=("page", "last"), pages=("page", "size"),
                                    total_dwell=("dwell_seconds", "sum"),
                                    revisits=("page", lambda x: int(len(x) - x.nunique())))
    s["completed"] = s["last_page"] == FINAL
    return s.reset_index()


def page_table(df: pd.DataFrame) -> pd.DataFrame:
    """Per page: views, sessions, dwell (mean and median), exits and exit rate (exits / sessions viewing the page)."""
    s = sessions_table(df)
    exits = s.loc[~s["completed"], "last_page"].value_counts()
    t = df.groupby("page").agg(views=("page", "size"), sessions=("session_id", "nunique"),
                               mean_dwell_seconds=("dwell_seconds", "mean"),
                               median_dwell_seconds=("dwell_seconds", "median")).reset_index()
    t["exits"] = t["page"].map(exits).fillna(0).astype(int)
    t["exit_rate"] = [safe_div(e, n) for e, n in zip(t["exits"], t["sessions"])]
    t["order"] = t["page"].map({p: i for i, p in enumerate(JOURNEY_STAGES)})
    t["page_label"] = t["page"].map(STAGE_LABELS)
    return t.sort_values("order").drop(columns="order").reset_index(drop=True)


def transitions(df: pd.DataFrame) -> pd.DataFrame:
    o = df.sort_values(["session_id", "event_index"]).copy()
    o["next_page"] = o.groupby("session_id")["page"].shift(-1)
    t = o.dropna(subset=["next_page"]).groupby(["page", "next_page"]).size().rename("transitions").reset_index()
    order = {p: i for i, p in enumerate(JOURNEY_STAGES)}
    t["direction"] = ["back" if order[b] < order[a] else ("forward" if order[b] > order[a] else "repeat")
                      for a, b in zip(t["page"], t["next_page"])]
    for c in ("page", "next_page"):
        t[c] = t[c].map(STAGE_LABELS)
    return t.sort_values("transitions", ascending=False).reset_index(drop=True)


def top_paths(df: pd.DataFrame, n: int = 15) -> pd.DataFrame:
    s = sessions_table(df)
    p = s.groupby("path").agg(sessions=("session_id", "size"), completed=("completed", "sum")).reset_index()
    p["share_of_sessions"] = p["sessions"] / p["sessions"].sum()
    p["completion_rate"] = p["completed"] / p["sessions"]
    return p.sort_values("sessions", ascending=False).head(n).reset_index(drop=True)


def dwell_by_outcome(df: pd.DataFrame) -> pd.DataFrame:
    """Median dwell per page for sessions that completed vs did not. Descriptive: longer dwell is not a cause."""
    s = sessions_table(df)[["session_id", "completed"]]
    d = df.merge(s, on="session_id")
    t = d.groupby(["page", "completed"])["dwell_seconds"].median().unstack()
    t = t.rename(columns={True: "median_dwell_completed", False: "median_dwell_not_completed"}).reset_index()
    t["page_label"] = t["page"].map(STAGE_LABELS)
    t["order"] = t["page"].map({p: i for i, p in enumerate(JOURNEY_STAGES)})
    return t.sort_values("order").drop(columns="order").reset_index(drop=True)


def summary(df: pd.DataFrame) -> dict:
    s = sessions_table(df)
    return {"sessions": int(len(s)), "completed": int(s["completed"].sum()),
            "abandoned": int((~s["completed"]).sum()), "completion_rate": safe_div(int(s["completed"].sum()), len(s)),
            "sessions_with_back_navigation": int((s["revisits"] > 0).sum()),
            "median_pages_per_session": float(s["pages"].median()),
            "median_session_seconds": float(s["total_dwell"].median())}


CAUSAL_NOTE = ("Paths, dwell and exits are descriptive. A long dwell can mean interest or confusion, and an exit shows "
               "where a visitor left, not why. Use them to choose what to test, not as evidence of a cause.")
