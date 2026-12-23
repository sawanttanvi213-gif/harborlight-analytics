"""Per-run application context: shared repository, AI client and the active brand."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from .ai.client import AIClient
from .config import Settings, load_settings
from .db import connect, init_db
from .demo_data import seed_demo_brands
from .repositories import Repository


@dataclass
class AppContext:
    repo: Repository
    ai: AIClient
    settings: Settings
    brand: dict | None


@st.cache_resource(show_spinner=False)
def _repo_for(db_path: str) -> Repository:
    conn = connect(db_path)
    init_db(conn)
    repo = Repository(conn)
    seed_demo_brands(repo)   # the one fictional brand, with its synthetic data loaded
    return repo


def get_repo(settings: Settings | None = None) -> Repository:
    settings = settings or load_settings()
    return _repo_for(str(settings.db_path))


def build_context(brand_id: str | None) -> AppContext:
    settings = load_settings()
    repo = get_repo(settings)
    ai = AIClient(settings, usage_logger=repo.log_ai_call)
    brand = repo.get_brand(brand_id) if brand_id else None
    return AppContext(repo=repo, ai=ai, settings=settings, brand=brand)


def go(page: str) -> None:
    """on_click callback to navigate to another page."""
    st.session_state["nav"] = page
