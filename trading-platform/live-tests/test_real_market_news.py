"""Explicitly opted-in connectivity tests: exactly one request per provider."""

import os
import sys
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.config import settings

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_PROVIDER_TESTS") != "1",
    reason="External API quota: RUN_LIVE_PROVIDER_TESTS=1 required",
)


def guard(base_url, host, path, key):
    assert not settings.enable_live_trading, "Live smoke requires paper-only configuration"
    if not key:
        pytest.skip("Provider credential is absent")
    url = urlsplit(base_url)
    assert (
        url.scheme == "https" and url.hostname == host and url.port in (None, 443)
        and url.path.rstrip("/") == path and not url.username and not url.password
        and not url.query and not url.fragment
    ), "Smoke accepts only the expected official provider endpoint"


def get_once(url, **kwargs):
    try:
        with httpx.Client(timeout=15, follow_redirects=False) as client:
            response = client.get(url, **kwargs)
        if response.status_code != 200:
            pytest.fail(f"Provider HTTP {response.status_code}; response body omitted", pytrace=False)
        return response.json()
    except (httpx.HTTPError, ValueError):
        pytest.fail("Provider transport or JSON failure; credential-bearing details omitted", pytrace=False)


def test_real_twelve_data_nse_quote():
    guard(settings.twelve_data_base_url, "api.twelvedata.com", "", settings.twelve_data_api_key)
    payload = get_once(
        "https://api.twelvedata.com/quote",
        params={"symbol": "INFY:NSE", "interval": "1min", "timezone": "UTC",
                "apikey": settings.twelve_data_api_key},
    )
    assert isinstance(payload, dict) and payload.get("status") != "error", "Provider rejected quote"
    assert payload.get("symbol") == "INFY", "Unexpected symbol"
    assert payload.get("exchange") == "NSE", "Unexpected exchange"
    assert payload.get("currency") == "INR", "Unexpected currency"
    assert Decimal(str(payload.get("close", 0))) > 0, "Missing positive closing price"


def test_real_newsapi_company_search():
    guard(settings.news_api_base_url, "newsapi.org", "/v2", settings.news_api_key)
    payload = get_once(
        "https://newsapi.org/v2/everything",
        headers={"X-Api-Key": settings.news_api_key},
        params={"q": '"Infosys"', "language": "en", "pageSize": 1, "sortBy": "publishedAt"},
    )
    assert isinstance(payload, dict) and payload.get("status") == "ok", "Provider rejected search"
    assert isinstance(payload.get("articles"), list), "Malformed article collection"
    # An empty successful search verifies connectivity, not presence of fresh company news.
