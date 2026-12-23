"""The real OpenAI transport, with the SDK client mocked: error mapping and usage extraction."""

import httpx
import openai
import pytest

from src.mi.ai import client as client_mod
from src.mi.ai.client import AIClient, AIRateLimited, AIRequestFailed
from src.mi.ai.services import synthesize_research
from tests.conftest import make_settings

ROWS = [{"ref": "R001", "text": "I want a personal gift"}]
GOOD = ('{"executive_summary":"A summary of research.","insights":[{"category":"need","statement":"Wants personal gifts",'
        '"evidence_type":"evidence","evidence_refs":["R001"]}]}')


def _resp(status):
    return httpx.Response(status, request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"))


class FakeOpenAI:
    behaviour = None
    last_kwargs = None

    def __init__(self, **kwargs):
        FakeOpenAI.init_kwargs = kwargs
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        FakeOpenAI.last_kwargs = kwargs
        if isinstance(FakeOpenAI.behaviour, Exception):
            raise FakeOpenAI.behaviour
        msg = type("M", (), {"content": FakeOpenAI.behaviour})
        usage = type("U", (), {"prompt_tokens": 12, "completion_tokens": 7})
        return type("R", (), {"choices": [type("C", (), {"message": msg})], "usage": usage})


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    logged = []
    c = AIClient(make_settings(openai_api_key="sk-test-not-real"), usage_logger=lambda *a: logged.append(a))
    c.logged = logged
    return c


def test_success_path_sends_json_mode_token_cap_and_logs_usage(ai):
    FakeOpenAI.behaviour = GOOD
    res = synthesize_research(ai, {"name": "B"}, ROWS)
    kw = FakeOpenAI.last_kwargs
    assert kw["response_format"] == {"type": "json_object"} and kw["max_completion_tokens"] == 1000 and kw["model"] == "test-model"
    assert res.source == "openai" and ai.mode == "openai"
    assert ai.logged[0][3:] == (12, 7)  # real token usage recorded for the usage meter


def test_rate_limit_maps_to_friendly_error(ai):
    FakeOpenAI.behaviour = openai.RateLimitError("rl", response=_resp(429), body=None)
    with pytest.raises(AIRateLimited, match="rate limited"):
        synthesize_research(ai, {"name": "B"}, ROWS)


@pytest.mark.parametrize("exc,text", [
    (openai.AuthenticationError("bad", response=_resp(401), body=None), "key was rejected"),
    (openai.APIConnectionError(request=httpx.Request("POST", "https://x")), "Could not reach"),
    (openai.InternalServerError("boom", response=_resp(500), body=None), "HTTP 500"),
])
def test_other_failures_map_to_friendly_errors(ai, exc, text):
    FakeOpenAI.behaviour = exc
    with pytest.raises(AIRequestFailed, match=text):
        synthesize_research(ai, {"name": "B"}, ROWS)


def test_api_key_never_appears_in_prompts_or_errors(ai):
    FakeOpenAI.behaviour = GOOD
    synthesize_research(ai, {"name": "B"}, ROWS)
    assert "sk-test-not-real" not in str(FakeOpenAI.last_kwargs["messages"])
    FakeOpenAI.behaviour = openai.AuthenticationError("bad", response=_resp(401), body=None)
    with pytest.raises(AIRequestFailed) as e:
        synthesize_research(ai, {"name": "B"}, ROWS)
    assert "sk-test-not-real" not in str(e.value)
