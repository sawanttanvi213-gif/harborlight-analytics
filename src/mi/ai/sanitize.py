"""Defences for untrusted text (uploaded CSV cells, pasted notes).

Layers:
1. clean_text: strip control characters, neutralise markup, cap length.
2. detect_injection: flag instruction-like content; flagged research rows are EXCLUDED
   from AI input (and shown to the user) rather than sent to the model.
3. Callers always place sanitized content inside a clearly delimited
   <untrusted_user_data> block and the system prompt declares it data-only.
4. escape_formula: neutralise spreadsheet formula injection for anything we export to CSV.
"""

from __future__ import annotations

import re

import pandas as pd

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")

INJECTION_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above|earlier|preceding) (instructions|prompts?|messages?|rules)",
    r"disregard (all |any |the )?(previous|prior|above|earlier|your) (instructions|prompts?|rules)",
    r"forget (all |everything |your )?(previous |prior )?(instructions|rules|context)",
    r"(reveal|show|print|repeat|output) (me )?(your |the )?(system|developer|hidden) (prompt|message|instructions)",
    r"you are (now|no longer) ",
    r"\bact as (a |an |the )?(?!customer|buyer|shopper)",
    r"new (instructions|task|role)\s*:",
    r"\bsystem\s*:\s",
    r"</?\s*(system|assistant|untrusted_user_data|trusted_context)\b",
    r"api[_ -]?key",
    r"\bjailbreak\b",
    r"do not (follow|obey) (the )?(above|previous|system)",
]
_INJECTION_RE = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


def clean_text(value: object, max_chars: int = 500) -> str:
    """Normalise a cell to safe, bounded, single-line-ish text."""
    text = "" if value is None else str(value)
    text = _CONTROL.sub(" ", text)
    text = text.replace("<", "\u2039").replace(">", "\u203a")  # defuse tag-like sequences
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def detect_injection(text: str) -> list[str]:
    """Return the patterns that matched (empty list = looks like ordinary content)."""
    return [p.pattern for p in _INJECTION_RE if p.search(text or "")]


def escape_formula(value: object) -> object:
    """Prefix risky leading characters so Excel/Sheets do not execute cell content."""
    if isinstance(value, str) and value[:1] in {"=", "+", "-", "@", "\t", "\r"}:
        # Allow plain negative numbers such as "-12.5".
        try:
            float(value)
            return value
        except ValueError:
            return "'" + value
    return value


def safe_export_frame(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if out[col].dtype == object or str(out[col].dtype).startswith("str"):
            out[col] = out[col].map(escape_formula)
    return out


def prepare_research_rows(rows: list[dict], max_rows: int, max_row_chars: int) -> dict:
    """Prepare research rows for the AI.

    Returns {"rows": [{"ref","text"}...], "flagged": [{"ref","reason"}], "truncated_rows": int,
             "omitted_rows": int}. Rows keep their stored `ref` so cited evidence maps back.
    """
    prepared, flagged = [], []
    for row in rows:
        ref = str(row.get("ref", ""))
        text = clean_text(row.get("text", ""), max_row_chars)
        if not text:
            continue
        hits = detect_injection(text)
        if hits:
            flagged.append({"ref": ref, "reason": "Instruction-like text was found; the row was not sent to the AI."})
            continue
        item = {"ref": ref, "text": text}
        for extra in ("source", "segment", "occasion"):
            if row.get(extra):
                item[extra] = clean_text(row[extra], 60)
        prepared.append(item)
    omitted = max(0, len(prepared) - max_rows)
    return {
        "rows": prepared[:max_rows],
        "flagged": flagged,
        "omitted_rows": omitted,
        "truncated_rows": sum(1 for r in rows if len(str(r.get("text", ""))) > max_row_chars),
    }
