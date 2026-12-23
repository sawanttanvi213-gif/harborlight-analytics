"""Data access layer. All reads are scoped by brand_id to guarantee brand separation."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .db import new_id

BRAND_FIELDS = [
    "name", "category", "offering", "audience", "positioning", "voice",
    "objectives", "customer_problems", "channels", "constraints", "campaign_concept",
]
MEASUREMENT_PROFILES = {
    "general": "General (campaign performance only)",
    "travel": "Travel bookings (cruise case)",
}
ANALYTICS_KINDS = {"journey", "cohort", "offer", "experiment", "clickstream"}
DECISIONS = {
    "undecided": "Not decided yet",
    "roll_out": "Roll out the treatment",
    "do_not_roll_out": "Do not roll out",
    "continue_as_planned": "Continue to the planned sample size",
    "redesign_rerun": "Redesign and rerun",
    "inconclusive": "Record as inconclusive",
}
# Decisions saved by v0.2 stay readable; they can no longer be chosen for new decisions.
LEGACY_DECISIONS = {
    "adopt_treatment": "Adopt the treatment (v0.2)",
    "keep_control": "Keep the control (v0.2)",
    "extend_or_rerun": "Extend or rerun the test (v0.2)",
    "stop_inconclusive": "Stop: inconclusive (v0.2)",
}
ALL_DECISION_LABELS = {**DECISIONS, **LEGACY_DECISIONS}
RECO_STATUSES = {"pending_review": "Waiting for review", "approved": "Approved by a person", "rejected": "Rejected"}
EXPERIMENT_FIELDS = [
    "title", "hypothesis", "control_concept", "alternative_concept", "design_type",
    "primary_kpi", "guardrail_metrics", "measurement_method", "observation_period",
    "expected_learning", "status", "business_problem", "baseline_rate", "mde", "mde_type", "alpha", "power",
    "required_sample_per_arm", "daily_eligible_units", "expected_duration_days", "stopping_criteria",
    "practical_threshold",
]


def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
    """Convert a row to a dict, decoding *_json columns into their parsed key."""
    if row is None:
        return None
    out: dict[str, Any] = {}
    for key in row.keys():
        value = row[key]
        if key.endswith("_json"):
            out[key[:-5]] = json.loads(value) if value else None
        else:
            out[key] = value
    return out


def _decode_all(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [_decode(r) for r in rows]  # type: ignore[misc]


class Repository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ------------------------------------------------------------------ brands
    def create_brand(self, is_demo: bool = False, measurement_profile: str = "general", **fields: Any) -> str:
        if not str(fields.get("name", "")).strip():
            raise ValueError("A brand needs a name.")
        if measurement_profile not in MEASUREMENT_PROFILES:
            raise ValueError(f"Unknown measurement profile: {measurement_profile}")
        bid = new_id("brd")
        data = {k: fields.get(k, "") for k in BRAND_FIELDS}
        cols = ", ".join(["id", *data.keys(), "is_demo", "measurement_profile"])
        marks = ", ".join("?" for _ in range(len(data) + 3))
        self.conn.execute(
            f"INSERT INTO brands ({cols}) VALUES ({marks})",
            [bid, *data.values(), int(is_demo), measurement_profile],
        )
        self.conn.commit()
        return bid

    def update_brand(self, brand_id: str, **fields: Any) -> None:
        data = {k: v for k, v in fields.items() if k in BRAND_FIELDS or k == "measurement_profile"}
        if "measurement_profile" in data and data["measurement_profile"] not in MEASUREMENT_PROFILES:
            raise ValueError(f"Unknown measurement profile: {data['measurement_profile']}")
        if not data:
            return
        sets = ", ".join(f"{k} = ?" for k in data) + ", updated_at = CURRENT_TIMESTAMP"
        self.conn.execute(f"UPDATE brands SET {sets} WHERE id = ?", [*data.values(), brand_id])
        self.conn.commit()

    def get_brand(self, brand_id: str) -> dict | None:
        return _decode(self.conn.execute("SELECT * FROM brands WHERE id = ?", (brand_id,)).fetchone())

    def list_brands(self) -> list[dict]:
        return _decode_all(self.conn.execute("SELECT * FROM brands ORDER BY is_demo DESC, name").fetchall())

    def brand_by_name(self, name: str) -> dict | None:
        return _decode(self.conn.execute("SELECT * FROM brands WHERE name = ?", (name,)).fetchone())

    # ---------------------------------------------------------------- research
    def add_research_dataset(self, brand_id: str, name: str, source_label: str, rows: list[dict]) -> str:
        did = new_id("rds")
        self.conn.execute(
            "INSERT INTO research_datasets (id, brand_id, name, source_label, rows_json, row_count) VALUES (?,?,?,?,?,?)",
            (did, brand_id, name, source_label, json.dumps(rows), len(rows)),
        )
        self.conn.commit()
        return did

    def list_research_datasets(self, brand_id: str) -> list[dict]:
        return _decode_all(self.conn.execute(
            "SELECT * FROM research_datasets WHERE brand_id = ? ORDER BY created_at DESC, rowid DESC", (brand_id,)
        ).fetchall())

    def get_research_dataset(self, dataset_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM research_datasets WHERE id = ? AND brand_id = ?", (dataset_id, brand_id)
        ).fetchone())

    def add_insights(self, brand_id: str, dataset_id: str | None, items: list[dict], ai_source: str) -> list[str]:
        ids = []
        for it in items:
            iid = new_id("ins")
            self.conn.execute(
                """INSERT INTO insights (id, brand_id, dataset_id, category, statement, original_statement,
                   evidence_type, evidence_refs_json, confidence, status, ai_source)
                   VALUES (?,?,?,?,?,?,?,?,?, 'proposed', ?)""",
                (iid, brand_id, dataset_id, it["category"], it["statement"], it["statement"],
                 it["evidence_type"], json.dumps(it.get("evidence_refs", [])), it.get("confidence", "low"), ai_source),
            )
            ids.append(iid)
        self.conn.commit()
        return ids

    def list_insights(self, brand_id: str, status: str | None = None, dataset_id: str | None = None) -> list[dict]:
        sql = "SELECT * FROM insights WHERE brand_id = ?"
        params: list[Any] = [brand_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        if dataset_id:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        sql += " ORDER BY created_at, rowid"
        return _decode_all(self.conn.execute(sql, params).fetchall())

    def get_insight(self, insight_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM insights WHERE id = ? AND brand_id = ?", (insight_id, brand_id)).fetchone())

    def update_insight(self, insight_id: str, brand_id: str, statement: str | None = None, status: str | None = None) -> None:
        if status and status not in {"proposed", "approved", "rejected"}:
            raise ValueError(f"Invalid insight status: {status}")
        sets, params = [], []
        if statement is not None:
            sets.append("statement = ?")
            params.append(statement)
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if not sets:
            return
        sets.append("updated_at = CURRENT_TIMESTAMP")
        self.conn.execute(
            f"UPDATE insights SET {', '.join(sets)} WHERE id = ? AND brand_id = ?", [*params, insight_id, brand_id])
        self.conn.commit()

    def save_report(self, brand_id: str, dataset_id: str | None, content: dict, ai_source: str) -> str:
        rid = new_id("rpt")
        self.conn.execute(
            "INSERT INTO research_reports (id, brand_id, dataset_id, content_json, ai_source) VALUES (?,?,?,?,?)",
            (rid, brand_id, dataset_id, json.dumps(content), ai_source))
        self.conn.commit()
        return rid

    def latest_report(self, brand_id: str, dataset_id: str | None = None) -> dict | None:
        sql, params = "SELECT * FROM research_reports WHERE brand_id = ?", [brand_id]
        if dataset_id:
            sql += " AND dataset_id = ?"
            params.append(dataset_id)
        sql += " ORDER BY created_at DESC, rowid DESC LIMIT 1"
        return _decode(self.conn.execute(sql, params).fetchone())

    # --------------------------------------------------------------- campaigns
    def create_campaign(self, brand_id: str, name: str, brief: dict, context: list[tuple[str, str]] | None = None) -> str:
        if not name.strip():
            raise ValueError("A campaign needs a name.")
        cid = new_id("cmp")
        self.conn.execute(
            "INSERT INTO campaigns (id, brand_id, name, brief_json) VALUES (?,?,?,?)",
            (cid, brand_id, name.strip(), json.dumps(brief)))
        for ref_type, ref_id in context or []:
            self._link_context(cid, brand_id, ref_type, ref_id)
        self.conn.commit()
        return cid

    def _link_context(self, campaign_id: str, brand_id: str, ref_type: str, ref_id: str) -> None:
        """Link only records that belong to the same brand (enforces brand separation)."""
        table = {"insight": "insights", "learning": "learnings", "experiment": "experiments"}.get(ref_type)
        if table is None:
            raise ValueError(f"Unknown context type: {ref_type}")
        owner = self.conn.execute(f"SELECT brand_id FROM {table} WHERE id = ?", (ref_id,)).fetchone()
        if owner is None or owner["brand_id"] != brand_id:
            raise ValueError(f"{ref_type} {ref_id} does not belong to this brand.")
        self.conn.execute(
            "INSERT OR IGNORE INTO campaign_context (campaign_id, ref_type, ref_id) VALUES (?,?,?)",
            (campaign_id, ref_type, ref_id))

    def set_campaign_context(self, campaign_id: str, brand_id: str, context: list[tuple[str, str]]) -> None:
        self.conn.execute("DELETE FROM campaign_context WHERE campaign_id = ?", (campaign_id,))
        for ref_type, ref_id in context:
            self._link_context(campaign_id, brand_id, ref_type, ref_id)
        self.conn.commit()

    def campaign_context(self, campaign_id: str, ref_type: str | None = None) -> list[str]:
        sql, params = "SELECT ref_type, ref_id FROM campaign_context WHERE campaign_id = ?", [campaign_id]
        if ref_type:
            sql += " AND ref_type = ?"
            params.append(ref_type)
        return [r["ref_id"] for r in self.conn.execute(sql, params).fetchall()]

    def update_campaign(self, campaign_id: str, brand_id: str, **fields: Any) -> None:
        allowed = {"name", "brief", "output", "status", "ai_source"}
        sets, params = [], []
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key in {"brief", "output"}:
                sets.append(f"{key}_json = ?")
                params.append(json.dumps(value))
            else:
                if key == "status" and value not in {"draft", "approved"}:
                    raise ValueError(f"Invalid campaign status: {value}")
                sets.append(f"{key} = ?")
                params.append(value)
        if not sets:
            return
        sets.append("updated_at = CURRENT_TIMESTAMP")
        self.conn.execute(
            f"UPDATE campaigns SET {', '.join(sets)} WHERE id = ? AND brand_id = ?", [*params, campaign_id, brand_id])
        self.conn.commit()

    def get_campaign(self, campaign_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM campaigns WHERE id = ? AND brand_id = ?", (campaign_id, brand_id)).fetchone())

    def list_campaigns(self, brand_id: str, status: str | None = None) -> list[dict]:
        sql, params = "SELECT * FROM campaigns WHERE brand_id = ?", [brand_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY updated_at DESC, rowid DESC"
        return _decode_all(self.conn.execute(sql, params).fetchall())

    def save_evaluation(self, campaign_id: str, concept_index: int, scores: dict, source: str) -> str:
        eid = new_id("evl")
        self.conn.execute(
            "INSERT INTO concept_evaluations (id, campaign_id, concept_index, scores_json, source) VALUES (?,?,?,?,?)",
            (eid, campaign_id, concept_index, json.dumps(scores), source))
        self.conn.commit()
        return eid

    def latest_evaluations(self, campaign_id: str) -> dict[int, dict]:
        rows = self.conn.execute(
            "SELECT * FROM concept_evaluations WHERE campaign_id = ? ORDER BY created_at, rowid", (campaign_id,)
        ).fetchall()
        latest: dict[int, dict] = {}
        for r in rows:
            latest[r["concept_index"]] = _decode(r)  # later rows overwrite earlier ones
        return latest

    # ------------------------------------------------------------- experiments
    def create_experiment(self, brand_id: str, campaign_id: str | None = None, origin: str = "campaign",
                          source_analysis_id: str | None = None, **fields: Any) -> str:
        if fields.get("design_type") not in {"randomized_ab", "observational"}:
            raise ValueError("design_type must be 'randomized_ab' or 'observational'.")
        if not str(fields.get("hypothesis", "")).strip():
            raise ValueError("An experiment needs a hypothesis.")
        if campaign_id is not None:
            camp = self.get_campaign(campaign_id, brand_id)
            if camp is None:
                raise ValueError("Campaign does not belong to this brand.")
        eid = new_id("exp")
        numeric = {"baseline_rate", "mde", "alpha", "power", "required_sample_per_arm", "daily_eligible_units",
                   "expected_duration_days", "practical_threshold"}
        data = {k: fields.get(k, None if k in numeric else "") for k in EXPERIMENT_FIELDS}
        data["mde_type"] = data["mde_type"] or "absolute"
        data["title"] = data["title"] or str(fields["hypothesis"])[:60]
        data["status"] = data["status"] or "planned"
        cols = ["id", "brand_id", "campaign_id", "origin", "source_analysis_id", *data.keys()]
        self.conn.execute(
            f"INSERT INTO experiments ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
            [eid, brand_id, campaign_id, origin, source_analysis_id, *data.values()])
        self.conn.commit()
        return eid

    def update_experiment(self, experiment_id: str, brand_id: str, **fields: Any) -> None:
        data = {k: v for k, v in fields.items() if k in EXPERIMENT_FIELDS}
        if data.get("design_type") not in (None, "randomized_ab", "observational"):
            raise ValueError("design_type must be 'randomized_ab' or 'observational'.")
        if data.get("status") not in (None, "planned", "running", "completed", "abandoned"):
            raise ValueError("Invalid experiment status.")
        if not data:
            return
        sets = ", ".join(f"{k} = ?" for k in data) + ", updated_at = CURRENT_TIMESTAMP"
        self.conn.execute(
            f"UPDATE experiments SET {sets} WHERE id = ? AND brand_id = ?", [*data.values(), experiment_id, brand_id])
        self.conn.commit()

    def get_experiment(self, experiment_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM experiments WHERE id = ? AND brand_id = ?", (experiment_id, brand_id)).fetchone())

    def list_experiments(self, brand_id: str | None = None, campaign_id: str | None = None,
                         origin: str | None = None) -> list[dict]:
        sql, params, where = "SELECT * FROM experiments", [], []
        if brand_id:
            where.append("brand_id = ?")
            params.append(brand_id)
        if campaign_id:
            where.append("campaign_id = ?")
            params.append(campaign_id)
        if origin:
            where.append("origin = ?")
            params.append(origin)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY updated_at DESC, rowid DESC"
        return _decode_all(self.conn.execute(sql, params).fetchall())

    # ------------------------------------------------------------- performance
    def add_perf_dataset(self, brand_id: str, name: str, source_label: str, csv_text: str,
                         validation: dict, row_count: int, campaign_id: str | None = None,
                         experiment_id: str | None = None) -> str:
        if experiment_id and not self.get_experiment(experiment_id, brand_id):
            raise ValueError("Experiment does not belong to this brand.")
        if campaign_id and not self.get_campaign(campaign_id, brand_id):
            raise ValueError("Campaign does not belong to this brand.")
        pid = new_id("pfd")
        self.conn.execute(
            """INSERT INTO perf_datasets (id, brand_id, campaign_id, experiment_id, name, source_label,
               csv_text, validation_json, row_count) VALUES (?,?,?,?,?,?,?,?,?)""",
            (pid, brand_id, campaign_id, experiment_id, name, source_label, csv_text, json.dumps(validation), row_count))
        self.conn.commit()
        return pid

    def list_perf_datasets(self, brand_id: str) -> list[dict]:
        return _decode_all(self.conn.execute(
            "SELECT * FROM perf_datasets WHERE brand_id = ? ORDER BY created_at DESC, rowid DESC", (brand_id,)).fetchall())

    def get_perf_dataset(self, dataset_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM perf_datasets WHERE id = ? AND brand_id = ?", (dataset_id, brand_id)).fetchone())

    def save_analysis(self, brand_id: str, perf_dataset_id: str | None, facts: dict, analysis: dict,
                      grounding: dict, ai_source: str, filters: dict | None = None,
                      campaign_id: str | None = None, experiment_id: str | None = None) -> str:
        aid = new_id("ana")
        self.conn.execute(
            """INSERT INTO analyses (id, brand_id, perf_dataset_id, campaign_id, experiment_id, facts_json,
               analysis_json, grounding_json, filters_json, ai_source) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (aid, brand_id, perf_dataset_id, campaign_id, experiment_id, json.dumps(facts), json.dumps(analysis),
             json.dumps(grounding), json.dumps(filters or {}), ai_source))
        self.conn.commit()
        return aid

    def list_analyses(self, brand_id: str) -> list[dict]:
        return _decode_all(self.conn.execute(
            "SELECT * FROM analyses WHERE brand_id = ? ORDER BY created_at DESC, rowid DESC", (brand_id,)).fetchall())

    def get_analysis(self, analysis_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM analyses WHERE id = ? AND brand_id = ?", (analysis_id, brand_id)).fetchone())

    # --------------------------------------------------------------- learnings
    def add_learning(self, brand_id: str, text: str, analysis_id: str | None = None,
                     experiment_id: str | None = None, campaign_id: str | None = None,
                     briefing_id: str | None = None, experiment_result_id: str | None = None) -> str:
        if not text.strip():
            raise ValueError("A learning cannot be empty.")
        if analysis_id and not self.get_analysis(analysis_id, brand_id):
            raise ValueError("Analysis does not belong to this brand.")
        if briefing_id and not self.get_briefing(briefing_id, brand_id):
            raise ValueError("Briefing does not belong to this brand.")
        if experiment_id and not self.get_experiment(experiment_id, brand_id):
            raise ValueError("Experiment does not belong to this brand.")
        lid = new_id("lrn")
        self.conn.execute(
            "INSERT INTO learnings (id, brand_id, analysis_id, experiment_id, campaign_id, text, briefing_id, "
            "experiment_result_id) VALUES (?,?,?,?,?,?,?,?)",
            (lid, brand_id, analysis_id, experiment_id, campaign_id, text.strip(), briefing_id, experiment_result_id))
        self.conn.commit()
        return lid

    def list_learnings(self, brand_id: str) -> list[dict]:
        return _decode_all(self.conn.execute(
            "SELECT * FROM learnings WHERE brand_id = ? ORDER BY created_at DESC, rowid DESC", (brand_id,)).fetchall())

    # ------------------------------------------------------- analytics datasets
    def add_analytics_dataset(self, brand_id: str, kind: str, name: str, source_label: str, csv_text: str,
                              validation: dict, row_count: int) -> str:
        if kind not in ANALYTICS_KINDS:
            raise ValueError(f"Unknown dataset kind: {kind}")
        if self.get_brand(brand_id) is None:
            raise ValueError("Brand not found.")
        did = new_id("ads")
        self.conn.execute(
            """INSERT INTO analytics_datasets (id, brand_id, kind, name, source_label, csv_text, validation_json, row_count)
               VALUES (?,?,?,?,?,?,?,?)""",
            (did, brand_id, kind, name, source_label, csv_text, json.dumps(validation), row_count))
        self.conn.commit()
        return did

    def list_analytics_datasets(self, brand_id: str, kind: str | None = None) -> list[dict]:
        sql, params = "SELECT * FROM analytics_datasets WHERE brand_id = ?", [brand_id]
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        sql += " ORDER BY created_at DESC, rowid DESC"
        return _decode_all(self.conn.execute(sql, params).fetchall())

    def get_analytics_dataset(self, dataset_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM analytics_datasets WHERE id = ? AND brand_id = ?", (dataset_id, brand_id)).fetchone())

    def latest_analytics_dataset(self, brand_id: str, kind: str) -> dict | None:
        rows = self.list_analytics_datasets(brand_id, kind)
        return rows[0] if rows else None

    # ------------------------------------------------------ experiment results
    def save_experiment_result(self, brand_id: str, experiment_id: str, source_label: str, stats: dict,
                               decision: str = "undecided", decision_note: str = "") -> str:
        exp = self.get_experiment(experiment_id, brand_id)
        if exp is None:
            raise ValueError("Experiment does not belong to this brand.")
        if decision not in DECISIONS:
            raise ValueError(f"Invalid decision: {decision}")
        if decision != "undecided" and not decision_note.strip():
            raise ValueError("Record why you made this decision (a short note) before saving it.")
        rid = new_id("exr")
        self.conn.execute(
            """INSERT INTO experiment_results (id, brand_id, experiment_id, source_label, design_type, control_units,
               control_conversions, treatment_units, treatment_conversions, alpha, stats_json, decision, decision_note,
               decided_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?, CASE WHEN ? = 'undecided' THEN NULL ELSE CURRENT_TIMESTAMP END)""",
            (rid, brand_id, experiment_id, source_label, stats["design_type"], stats["control_units"],
             stats["control_conversions"], stats["treatment_units"], stats["treatment_conversions"], stats["alpha"],
             json.dumps(stats), decision, decision_note.strip(), decision))
        self._log_decision(brand_id, experiment_id, rid, decision, decision_note)
        self.conn.commit()
        return rid

    def _log_decision(self, brand_id: str, experiment_id: str, result_id: str, decision: str, note: str) -> None:
        self.conn.execute("INSERT INTO experiment_decision_log (id, brand_id, experiment_id, result_id, decision, note) "
                          "VALUES (?,?,?,?,?,?)", (new_id("dlg"), brand_id, experiment_id, result_id, decision, note.strip()))

    def decision_log(self, brand_id: str, result_id: str | None = None) -> list[dict]:
        q = "SELECT * FROM experiment_decision_log WHERE brand_id = ?"
        args: list = [brand_id]
        if result_id:
            q += " AND result_id = ?"
            args.append(result_id)
        return [dict(r) for r in self.conn.execute(q + " ORDER BY created_at, rowid", args).fetchall()]

    def update_experiment_decision(self, result_id: str, brand_id: str, decision: str, note: str) -> None:
        if decision not in DECISIONS:
            raise ValueError(f"Invalid decision: {decision}")
        if decision != "undecided" and not note.strip():
            raise ValueError("Record why you made this decision (a short note) before saving it.")
        cur = self.conn.execute(
            "UPDATE experiment_results SET decision = ?, decision_note = ?, decided_at = CASE WHEN ? = 'undecided' "
            "THEN NULL ELSE CURRENT_TIMESTAMP END WHERE id = ? AND brand_id = ?",
            (decision, note.strip(), decision, result_id, brand_id))
        if cur.rowcount == 0:
            raise ValueError("Result not found for this brand.")
        exp_id = self.conn.execute("SELECT experiment_id FROM experiment_results WHERE id = ?", (result_id,)).fetchone()[0]
        self._log_decision(brand_id, exp_id, result_id, decision, note)
        self.conn.commit()

    # ------------------------------------------------------------ recommendations (AI analyst, human reviewed)
    def save_recommendations(self, brand_id: str, briefing_id: str | None, items: list[dict], ai_source: str) -> list[str]:
        if self.get_brand(brand_id) is None:
            raise ValueError("Unknown brand.")
        ids = []
        for it in items:
            rid = new_id("rec")
            self.conn.execute("INSERT INTO recommendations (id, brand_id, briefing_id, content_json, ai_source) "
                              "VALUES (?,?,?,?,?)", (rid, brand_id, briefing_id, json.dumps(it), ai_source))
            ids.append(rid)
        self.conn.commit()
        return ids

    def review_recommendation(self, rec_id: str, brand_id: str, status: str, note: str) -> None:
        if status not in RECO_STATUSES or status == "pending_review":
            raise ValueError("Choose approved or rejected.")
        if not note.strip():
            raise ValueError("Add a short reviewer note explaining the decision.")
        cur = self.conn.execute("UPDATE recommendations SET status = ?, reviewer_note = ?, reviewed_at = CURRENT_TIMESTAMP "
                                "WHERE id = ? AND brand_id = ?", (status, note.strip(), rec_id, brand_id))
        if cur.rowcount == 0:
            raise ValueError("Recommendation not found for this brand.")
        self.conn.commit()

    def list_recommendations(self, brand_id: str, status: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM recommendations WHERE brand_id = ?", [brand_id]
        if status:
            q += " AND status = ?"
            args.append(status)
        out = []
        for r in self.conn.execute(q + " ORDER BY created_at DESC, rowid DESC", args).fetchall():
            d = dict(r)
            d["content"] = json.loads(d.pop("content_json"))
            out.append(d)
        return out

    def get_experiment_result(self, result_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM experiment_results WHERE id = ? AND brand_id = ?", (result_id, brand_id)).fetchone())

    def list_experiment_results(self, brand_id: str | None = None, experiment_id: str | None = None) -> list[dict]:
        sql, params, where = "SELECT * FROM experiment_results", [], []
        if brand_id:
            where.append("brand_id = ?")
            params.append(brand_id)
        if experiment_id:
            where.append("experiment_id = ?")
            params.append(experiment_id)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY created_at DESC, rowid DESC"
        return _decode_all(self.conn.execute(sql, params).fetchall())

    # --------------------------------------------------------------- briefings
    def save_briefing(self, brand_id: str, scope: dict, facts: dict, briefing: dict, validation: dict,
                      ai_source: str) -> str:
        bid = new_id("brf")
        self.conn.execute(
            "INSERT INTO ai_briefings (id, brand_id, scope_json, facts_json, briefing_json, validation_json, ai_source) "
            "VALUES (?,?,?,?,?,?,?)",
            (bid, brand_id, json.dumps(scope), json.dumps(facts), json.dumps(briefing), json.dumps(validation), ai_source))
        self.conn.commit()
        return bid

    def get_briefing(self, briefing_id: str, brand_id: str) -> dict | None:
        return _decode(self.conn.execute(
            "SELECT * FROM ai_briefings WHERE id = ? AND brand_id = ?", (briefing_id, brand_id)).fetchone())

    def list_briefings(self, brand_id: str) -> list[dict]:
        return _decode_all(self.conn.execute(
            "SELECT * FROM ai_briefings WHERE brand_id = ? ORDER BY created_at DESC, rowid DESC", (brand_id,)).fetchall())

    # ------------------------------------------------------------------- usage
    def log_ai_call(self, task: str, model: str, source: str, prompt_tokens: int, completion_tokens: int) -> None:
        self.conn.execute(
            "INSERT INTO ai_calls (task, model, source, prompt_tokens, completion_tokens) VALUES (?,?,?,?,?)",
            (task, model, source, prompt_tokens, completion_tokens))
        self.conn.commit()

    def token_totals(self) -> dict:
        row = self.conn.execute(
            "SELECT COUNT(*) n, COALESCE(SUM(prompt_tokens),0) p, COALESCE(SUM(completion_tokens),0) c "
            "FROM ai_calls WHERE source = 'openai'").fetchone()
        return {"calls": row["n"], "prompt_tokens": row["p"], "completion_tokens": row["c"]}

    # ----------------------------------------------------------- traceability
    def trace_campaign(self, campaign_id: str, brand_id: str) -> dict:
        """Full lineage for one campaign: upstream research and downstream results."""
        camp = self.get_campaign(campaign_id, brand_id)
        if camp is None:
            raise ValueError("Campaign not found for this brand.")
        insight_ids = self.campaign_context(campaign_id, "insight")
        learning_ids = self.campaign_context(campaign_id, "learning")
        return {
            "campaign": camp,
            "insights": [i for i in (self.get_insight(x, brand_id) for x in insight_ids) if i],
            "learnings": [l for l in self.list_learnings(brand_id) if l["id"] in learning_ids],
            "experiments": self.list_experiments(brand_id, campaign_id=campaign_id),
            "analyses": [a for a in self.list_analyses(brand_id) if a["campaign_id"] == campaign_id],
        }
