from decimal import Decimal

import httpx
import pytest

from app.agents import DecisionAgent, MockAIProvider, XAIProvider, XAIProviderError
from app.config import settings


def evidence():
    return {
        "cycle_id": "gemini-test",
        "symbol": "ITC",
        "quote": {"price": "420"},
        "held": False,
        "technical": {"daily_trend": "UPTREND"},
        "source_ids": ["mock-fundamental-ITC"],
    }


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        item.request = httpx.Request("POST", url)
        return item


def test_gemini_identity_and_schema_request(monkeypatch):
    monkeypatch.setattr(settings, "xai_api_key", "test-key")
    monkeypatch.setattr(settings, "xai_base_url", "https://generativelanguage.googleapis.com/v1beta/openai")
    monkeypatch.setattr(settings, "xai_model", "gemini-test-model")
    proposal = MockAIProvider().propose(evidence())
    client = FakeClient([httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": proposal.model_dump_json()}}]})])
    provider = XAIProvider(client=client)

    assert provider.identity == {
        "provider": "Gemini",
        "model": "gemini-test-model",
        "endpoint_host": "generativelanguage.googleapis.com",
    }
    assert provider.propose(evidence()).symbol == "ITC"
    url, kwargs = client.calls[0]
    assert url == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert kwargs["json"]["response_format"]["type"] == "json_schema"
    assert kwargs["json"]["response_format"]["json_schema"]["strict"] is True
    assert kwargs["json"]["response_format"]["json_schema"]["schema"]["properties"]["symbol"]["type"] == "string"


def test_identity_requires_exact_official_host(monkeypatch):
    monkeypatch.setattr(settings, "xai_base_url", "https://generativelanguage.googleapis.com.attacker.test/v1beta/openai")
    assert XAIProvider(client=FakeClient([])).identity["provider"] == "OpenAI-compatible"


def test_gemini_retries_bad_retry_after_and_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "xai_api_key", "test-key")
    monkeypatch.setattr(settings, "xai_base_url", "https://generativelanguage.googleapis.com/v1beta/openai")
    monkeypatch.setattr(settings, "xai_max_retries", 1)
    delays = []
    client = FakeClient([
        httpx.Response(503, headers={"retry-after": "garbled"}),
        httpx.Response(503),
    ])
    with pytest.raises(XAIProviderError, match=r"Gemini temporarily unavailable \(503\)"):
        XAIProvider(client=client, sleep=delays.append).propose(evidence())
    assert len(client.calls) == 2
    assert delays == [1]


def test_gemini_truncated_response_fails_even_if_json_valid(monkeypatch):
    monkeypatch.setattr(settings, "xai_api_key", "test-key")
    monkeypatch.setattr(settings, "xai_base_url", "https://generativelanguage.googleapis.com/v1beta/openai")
    proposal = MockAIProvider().propose(evidence())
    client = FakeClient([httpx.Response(200, json={"choices": [{"finish_reason": "length", "message": {"content": proposal.model_dump_json()}}]})])
    with pytest.raises(XAIProviderError, match="invalid structured response"):
        XAIProvider(client=client).propose(evidence())


def test_gemini_empty_choices_fail_closed(monkeypatch):
    monkeypatch.setattr(settings, "xai_api_key", "test-key")
    monkeypatch.setattr(settings, "xai_base_url", "https://generativelanguage.googleapis.com/v1beta/openai")
    client = FakeClient([httpx.Response(200, json={"choices": []})])
    with pytest.raises(XAIProviderError, match="invalid structured response"):
        XAIProvider(client=client).propose(evidence())


@pytest.mark.parametrize("change,match", [
    ({"current_price": Decimal("421")}, "current price"),
    ({"estimated_order_value": Decimal("1")}, "order value"),
    ({"action": "NO_ACTION", "proposed_quantity": 1}, "non-trade action"),
    ({"action": "BUY", "proposed_quantity": 0, "estimated_order_value": Decimal("0")}, "omitted a trade quantity"),
])
def test_decision_grounding_rejects_inconsistent_model_math(change, match):
    proposal = MockAIProvider().propose(evidence()).model_copy(update=change)

    class Provider:
        def propose(self, _evidence):
            return proposal

    with pytest.raises(ValueError, match=match):
        DecisionAgent().decide(Provider(), evidence())
