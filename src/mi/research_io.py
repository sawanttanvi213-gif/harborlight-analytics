"""Parsing of uploaded customer-research CSVs into stored, citable rows (R001, R002, ...)."""

from __future__ import annotations

import io

import pandas as pd

TEXT_ALIASES = ["text", "feedback", "comment", "review", "response", "answer", "notes", "note", "quote", "verbatim"]
EXTRA_COLS = ["source", "segment", "occasion", "date"]
MAX_STORED_CHARS = 2000


def parse_research_csv(text: str, max_rows: int = 500) -> tuple[list[dict], list[str]]:
    """Return (rows, warnings). Raises ValueError with an actionable message for unusable files."""
    try:
        df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    except Exception as exc:
        raise ValueError(f"The file could not be read as CSV ({type(exc).__name__}). Save it as UTF-8 CSV and try again.") from exc
    if df.empty:
        raise ValueError("The file has no data rows.")
    df.columns = [str(c).strip().lower() for c in df.columns]
    text_col = next((c for c in TEXT_ALIASES if c in df.columns), None)
    if text_col is None:
        raise ValueError("No text column found. Add a column named 'text' (one customer comment, review or interview "
                         "note per row). Download the template to see the expected layout.")
    warnings: list[str] = []
    rows: list[dict] = []
    skipped_blank = skipped_example = 0
    for _, r in df.iterrows():
        body = str(r[text_col]).strip()
        if not body:
            skipped_blank += 1
            continue
        if body.upper().startswith("EXAMPLE ROW"):
            skipped_example += 1
            continue
        row = {"ref": f"R{len(rows) + 1:03d}", "text": body[:MAX_STORED_CHARS]}
        for extra in EXTRA_COLS:
            if extra in df.columns and str(r[extra]).strip():
                row[extra] = str(r[extra]).strip()[:80]
        rows.append(row)
    if skipped_blank:
        warnings.append(f"{skipped_blank} blank row(s) were skipped.")
    if skipped_example:
        warnings.append(f"{skipped_example} template example row(s) were skipped.")
    if not rows:
        raise ValueError("Every row was blank or an example row. Add real customer text and upload again.")
    if len(rows) > max_rows:
        warnings.append(f"Only the first {max_rows} rows were kept (file had {len(rows)}).")
        rows = rows[:max_rows]
    if len(rows) < 10:
        warnings.append("Fewer than 10 rows: any patterns found will be very tentative.")
    return rows, warnings
