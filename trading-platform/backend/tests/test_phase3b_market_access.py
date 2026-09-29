"""Confirmed entitlement denials remain unavailable, sanitized, and non-synthetic."""
import httpx
import pytest

from app.market_data import MarketScanner, ProviderAccessError, RealMarketDataProvider


def test_entitlement_denial_is_actionable_without_echoing_provider_body():
    client = httpx.Client(base_url="https://provider.test", transport=httpx.MockTransport(
        lambda _: httpx.Response(404, json={
            "status": "error", "code": 404,
            "message": "This symbol is available starting with the Grow or Venture plan. key=private-secret",
        })
    ))
    market = RealMarketDataProvider(api_key="private-secret", client=client)
    with pytest.raises(ProviderAccessError, match="subscription does not include") as caught:
        market.quote("ITC")
    assert "private-secret" not in str(caught.value)
    result = MarketScanner().scan(["ITC", "RELIANCE"], market)
    assert all(row["status"] == "UNAVAILABLE" for row in result)
    assert all(row["reason_code"] == "SUBSCRIPTION_REQUIRED" for row in result)
    assert all(row["research_priority"] == 0 for row in result)
