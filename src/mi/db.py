"""SQLite schema and connection helpers.

Every record that crosses a module boundary has a persistent prefixed ID
(brd_, ins_, cmp_, exp_, ana_, lrn_ ...) so traceability survives edits.
"""

from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS brands (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT DEFAULT '',
    offering TEXT DEFAULT '',
    audience TEXT DEFAULT '',
    positioning TEXT DEFAULT '',
    voice TEXT DEFAULT '',
    objectives TEXT DEFAULT '',
    customer_problems TEXT DEFAULT '',
    channels TEXT DEFAULT '',
    constraints TEXT DEFAULT '',
    campaign_concept TEXT DEFAULT '',
    is_demo INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS research_datasets (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    source_label TEXT NOT NULL,           -- 'user_upload' | 'demo_fictional'
    rows_json TEXT NOT NULL,              -- [{"ref": "R001", "text": ..., ...}]
    row_count INTEGER NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS insights (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    dataset_id TEXT REFERENCES research_datasets(id) ON DELETE SET NULL,
    category TEXT NOT NULL,
    statement TEXT NOT NULL,
    original_statement TEXT NOT NULL,
    evidence_type TEXT NOT NULL,          -- 'evidence' | 'inference' | 'hypothesis'
    evidence_refs_json TEXT DEFAULT '[]',
    confidence TEXT DEFAULT 'low',
    status TEXT DEFAULT 'proposed',       -- 'proposed' | 'approved' | 'rejected'
    ai_source TEXT DEFAULT 'openai',      -- 'openai' | 'demo' | 'human'
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS research_reports (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    dataset_id TEXT REFERENCES research_datasets(id) ON DELETE SET NULL,
    content_json TEXT NOT NULL,
    ai_source TEXT DEFAULT 'openai',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS campaigns (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    brief_json TEXT NOT NULL,
    output_json TEXT,
    ai_source TEXT,
    status TEXT DEFAULT 'draft',          -- 'draft' | 'approved'
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Links a campaign to the upstream records it was built from.
CREATE TABLE IF NOT EXISTS campaign_context (
    campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    ref_type TEXT NOT NULL,               -- 'insight' | 'learning' | 'experiment'
    ref_id TEXT NOT NULL,
    PRIMARY KEY (campaign_id, ref_type, ref_id)
);

CREATE TABLE IF NOT EXISTS concept_evaluations (
    id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    concept_index INTEGER NOT NULL,
    scores_json TEXT NOT NULL,
    source TEXT NOT NULL,                 -- 'openai' | 'demo' | 'human'
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS experiments (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    campaign_id TEXT REFERENCES campaigns(id) ON DELETE SET NULL,
    source_analysis_id TEXT,
    title TEXT NOT NULL,
    hypothesis TEXT NOT NULL,
    control_concept TEXT DEFAULT '',
    alternative_concept TEXT DEFAULT '',
    design_type TEXT NOT NULL,            -- 'randomized_ab' | 'observational'
    primary_kpi TEXT DEFAULT '',
    guardrail_metrics TEXT DEFAULT '',
    measurement_method TEXT DEFAULT '',
    observation_period TEXT DEFAULT '',
    expected_learning TEXT DEFAULT '',
    status TEXT DEFAULT 'planned',        -- planned | running | completed | abandoned
    origin TEXT DEFAULT 'campaign',       -- 'campaign' | 'growth_pilot'
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS perf_datasets (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    campaign_id TEXT REFERENCES campaigns(id) ON DELETE SET NULL,
    experiment_id TEXT REFERENCES experiments(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    source_label TEXT NOT NULL,           -- 'user_upload' | 'demo_synthetic'
    csv_text TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    perf_dataset_id TEXT REFERENCES perf_datasets(id) ON DELETE SET NULL,
    campaign_id TEXT REFERENCES campaigns(id) ON DELETE SET NULL,
    experiment_id TEXT REFERENCES experiments(id) ON DELETE SET NULL,
    facts_json TEXT NOT NULL,
    analysis_json TEXT NOT NULL,
    grounding_json TEXT DEFAULT '{}',
    filters_json TEXT DEFAULT '{}',
    ai_source TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS learnings (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    analysis_id TEXT REFERENCES analyses(id) ON DELETE SET NULL,
    experiment_id TEXT REFERENCES experiments(id) ON DELETE SET NULL,
    campaign_id TEXT REFERENCES campaigns(id) ON DELETE SET NULL,
    text TEXT NOT NULL,
    status TEXT DEFAULT 'human_reviewed',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ai_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task TEXT,
    model TEXT,
    source TEXT,
    prompt_tokens INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- v0.2: analytics datasets other than campaign performance (journey, cohort, offer, experiment, brand metrics).
CREATE TABLE IF NOT EXISTS analytics_datasets (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,                   -- journey | cohort | offer | experiment | inquiries | content | clickstream
    name TEXT NOT NULL,
    source_label TEXT NOT NULL,           -- 'user_upload' | 'demo_synthetic'
    csv_text TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- v0.2: calculated experiment results plus the human decision taken on them.
CREATE TABLE IF NOT EXISTS experiment_results (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    experiment_id TEXT NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
    source_label TEXT NOT NULL,           -- 'manual_entry' | 'user_upload' | 'demo_synthetic'
    design_type TEXT NOT NULL,
    control_units INTEGER NOT NULL,
    control_conversions INTEGER NOT NULL,
    treatment_units INTEGER NOT NULL,
    treatment_conversions INTEGER NOT NULL,
    alpha REAL NOT NULL,
    stats_json TEXT NOT NULL,
    decision TEXT DEFAULT 'undecided',    -- undecided | adopt_treatment | keep_control | extend_or_rerun | stop_inconclusive
    decision_note TEXT DEFAULT '',
    decided_at TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- v0.2: AI briefings over validated analytics facts (numbers come only from facts_json).
CREATE TABLE IF NOT EXISTS ai_briefings (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    scope_json TEXT NOT NULL,
    facts_json TEXT NOT NULL,
    briefing_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    ai_source TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_insights_brand ON insights(brand_id, status);
CREATE INDEX IF NOT EXISTS idx_adatasets_brand ON analytics_datasets(brand_id, kind);
CREATE TABLE IF NOT EXISTS experiment_decision_log (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    experiment_id TEXT NOT NULL,
    result_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    note TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS recommendations (
    id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
    briefing_id TEXT,
    content_json TEXT NOT NULL,
    status TEXT DEFAULT 'pending_review',   -- pending_review | approved | rejected
    reviewer_note TEXT DEFAULT '',
    ai_source TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_declog_brand ON experiment_decision_log(brand_id, result_id);
CREATE INDEX IF NOT EXISTS idx_reco_brand ON recommendations(brand_id);
CREATE INDEX IF NOT EXISTS idx_expres_brand ON experiment_results(brand_id, experiment_id);
CREATE INDEX IF NOT EXISTS idx_campaigns_brand ON campaigns(brand_id);
CREATE INDEX IF NOT EXISTS idx_experiments_brand ON experiments(brand_id);
CREATE INDEX IF NOT EXISTS idx_analyses_brand ON analyses(brand_id);
"""


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def connect(path: str | Path) -> sqlite3.Connection:
    """Open a connection (use ':memory:' for tests)."""
    path_str = str(path)
    if path_str != ":memory:":
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path_str, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA_VERSION = 3

# Additive column migrations: (table, column, definition). Applied only when the column is missing, so an
# existing database keeps every row. No column is ever dropped or rewritten.
COLUMN_MIGRATIONS = [
    ("brands", "measurement_profile", "TEXT DEFAULT 'general'"),   # general | travel
    ("learnings", "briefing_id", "TEXT"),
    ("learnings", "experiment_result_id", "TEXT"),
    ("experiments", "business_problem", "TEXT DEFAULT ''"),
    ("experiments", "baseline_rate", "REAL"),
    ("experiments", "mde", "REAL"),
    ("experiments", "mde_type", "TEXT DEFAULT 'absolute'"),
    ("experiments", "alpha", "REAL"),
    ("experiments", "power", "REAL"),
    ("experiments", "required_sample_per_arm", "INTEGER"),
    ("experiments", "daily_eligible_units", "REAL"),
    ("experiments", "expected_duration_days", "INTEGER"),
    ("experiments", "stopping_criteria", "TEXT DEFAULT ''"),
    ("experiments", "practical_threshold", "REAL"),
]

# Measurement profiles for the preconfigured demo brands (backfilled once on existing databases).
DEMO_PROFILES = {"Harborlight Voyages (fictional)": "travel"}


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Bring an existing database up to SCHEMA_VERSION without touching existing data. Returns applied steps."""
    applied = []
    for table, column, definition in COLUMN_MIGRATIONS:
        if column not in _columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            applied.append(f"{table}.{column}")
    # v0.3.1: the fictional travel brand was renamed. Rename the demo row once; never touch user-created brands.
    old, new = "Wavecrest Voyages (fictional)", "Harborlight Voyages (fictional)"
    if not conn.execute("SELECT 1 FROM brands WHERE name = ?", (new,)).fetchone():
        cur = conn.execute("UPDATE brands SET name = ? WHERE name = ? AND is_demo = 1", (new, old))
        if cur.rowcount:
            applied.append("brands.rename_travel_demo")
    # v0.5.0: the bundled case's display names lose their "(synthetic, fictional)" tags. Demo rows only; the
    # source_label columns still mark them as demo data. Runs before seeding, so the loader finds them by new name.
    renames = [
        ("UPDATE perf_datasets SET name = REPLACE(name, ' (synthetic, fictional)', '') "
         "WHERE source_label LIKE 'demo%' AND name LIKE '% (synthetic, fictional)'"),
        ("UPDATE analytics_datasets SET name = REPLACE(name, ' (synthetic, fictional)', '') "
         "WHERE source_label LIKE 'demo%' AND name LIKE '% (synthetic, fictional)'"),
        ("UPDATE research_datasets SET name = 'Traveller feedback for Harborlight Voyages' "
         "WHERE source_label LIKE 'demo%' AND name = 'Fictional traveller feedback for Harborlight Voyages'"),
        ("UPDATE experiments SET measurement_method = REPLACE(REPLACE(measurement_method, ' (fictional pilot).', ' (pilot).'), "
         "' (fictional).', '.') WHERE measurement_method LIKE '%(fictional%'"),
        ("UPDATE campaigns SET name = 'Compare cabins with confidence' "
         "WHERE name = 'Compare cabins with confidence (fictional)'"),
        ("UPDATE brands SET category = 'Cruise travel analytics case' "
         "WHERE is_demo = 1 AND name = 'Harborlight Voyages (fictional)' AND category = 'Fictional cruise travel analytics case'"),
        ("UPDATE brands SET audience = 'First-time cruisers and returning cruisers.', "
         "constraints = 'No affiliation with any real cruise line.' "
         "WHERE is_demo = 1 AND name = 'Harborlight Voyages (fictional)' AND audience LIKE 'Fictional first-time%'"),
        # Saved rule-based output written before the wording change ("Demo mode", "DEMO TEMPLATE", ...).
        ("UPDATE campaigns SET output_json = REPLACE(REPLACE(output_json, 'DEMO TEMPLATE (not AI).', "
         "'Rule-based template (not AI).'), 'Demo mode generated this', 'Rule-based mode generated this') "
         "WHERE output_json LIKE '%DEMO TEMPLATE%' OR output_json LIKE '%Demo mode generated%'"),
        ("UPDATE research_reports SET content_json = REPLACE(content_json, 'Demo mode only counts', "
         "'Rule-based mode only counts') WHERE content_json LIKE '%Demo mode only counts%'"),
        ("UPDATE concept_evaluations SET scores_json = REPLACE(scores_json, 'Demo heuristic: ', 'Rule-based: ') "
         "WHERE scores_json LIKE '%Demo heuristic: %'"),
        ("UPDATE ai_briefings SET briefing_json = REPLACE(briefing_json, 'Rule-based demo output;', 'Rule-based output;') "
         "WHERE briefing_json LIKE '%Rule-based demo output;%'"),
    ]
    for sql in renames:
        if conn.execute(sql).rowcount:
            applied.append("v050.display_names")
    if "brands.measurement_profile" in applied:
        for name, profile in DEMO_PROFILES.items():
            conn.execute("UPDATE brands SET measurement_profile = ? WHERE name = ? AND is_demo = 1", (profile, name))
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()
    return applied


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
    migrate(conn)
