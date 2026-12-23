"""Application configuration.

Credentials come from environment variables, a local .env file, or Streamlit
secrets. Nothing secret is ever hard-coded, logged, or echoed back to the UI.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"


def _load_dotenv(path: Path) -> None:
    """Minimal .env reader (no extra dependency). Existing env vars win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _truthy(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    db_path: Path
    openai_api_key: str | None
    model: str
    max_output_tokens: int
    max_input_chars: int
    max_research_rows: int
    max_row_chars: int
    demo_ai: bool
    live_tests: bool

    @property
    def has_api_key(self) -> bool:
        return bool(self.openai_api_key)


def _streamlit_secret(name: str) -> str | None:
    """Read a Streamlit secret without failing when no secrets file exists."""
    try:
        import streamlit as st

        value = st.secrets.get(name)  # type: ignore[attr-defined]
        return str(value) if value else None
    except Exception:
        return None


def load_settings() -> Settings:
    """Build settings from the current environment (re-read on every call)."""
    _load_dotenv(ROOT / ".env")
    key = os.environ.get("OPENAI_API_KEY") or _streamlit_secret("OPENAI_API_KEY")
    key = key.strip() if key else None
    return Settings(
        db_path=Path(os.environ.get("MI_DB_PATH", str(DATA_DIR / "marketing_intel.sqlite3"))),
        openai_api_key=key or None,
        model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        max_output_tokens=_int("MI_MAX_OUTPUT_TOKENS", 3000),
        max_input_chars=_int("MI_MAX_INPUT_CHARS", 24000),
        max_research_rows=_int("MI_MAX_RESEARCH_ROWS", 150),
        max_row_chars=_int("MI_MAX_ROW_CHARS", 500),
        demo_ai=_truthy(os.environ.get("MI_DEMO_AI")),
        live_tests=_truthy(os.environ.get("MI_RUN_LIVE_TESTS")),
    )
