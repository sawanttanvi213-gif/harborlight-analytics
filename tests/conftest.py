import json
from pathlib import Path

import pytest

from src.mi.ai.client import AIClient
from src.mi.config import Settings
from src.mi.db import connect, init_db
from src.mi.demo_data import SYNTHETIC_PERF, read_sample
from src.mi.repositories import Repository


def make_settings(**overrides) -> Settings:
    base = dict(db_path=Path(":memory:"), openai_api_key=None, model="test-model", max_output_tokens=1000,
                max_input_chars=24000, max_research_rows=150, max_row_chars=500, demo_ai=False, live_tests=False)
    base.update(overrides)
    return Settings(**base)


@pytest.fixture
def repo():
    conn = connect(":memory:")
    init_db(conn)
    return Repository(conn)


@pytest.fixture
def brand_a(repo):
    return repo.create_brand(name="Brand A", category="Crafts", objectives="Get inquiries", positioning="Personal",
                             voice="Warm", audience="Gift buyers", channels="Instagram", constraints="Solo")


@pytest.fixture
def brand_b(repo):
    return repo.create_brand(name="Brand B", category="Creator", objectives="Grow audience", positioning="Fun",
                             voice="Upbeat", audience="Young adults", channels="Reels", constraints="Solo")


@pytest.fixture
def perf_text():
    return read_sample(SYNTHETIC_PERF)


class FakeTransport:
    """Scripted stand-in for the OpenAI call. Records every message list it receives."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, messages, model, max_tokens):
        self.calls.append({"messages": messages, "model": model, "max_tokens": max_tokens})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return text, {"prompt_tokens": 100, "completion_tokens": 50}


@pytest.fixture
def make_ai():
    def _make(*replies, **settings_overrides):
        transport = FakeTransport(*replies)
        return AIClient(make_settings(**settings_overrides), transport=transport), transport
    return _make
