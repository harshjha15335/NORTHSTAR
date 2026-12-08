from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.market_data import ProviderError, RealMarketDataProvider, market_provider
from app.research import RealResearchProvider
from app.research_schemas import FundamentalAnalysis, NewsAnalysis


def recent(hours):
    """An ISO timestamp inside the 14-day news window, relative to now."""
    return (datetime.now(UTC) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def client(handler, base_url="https://provider.test"):
    return httpx.Client(transport=httpx.MockTransport(handler), base_url=base_url)


def test_live_quote_maps_nse_ohlcv_timestamp_and_caches():
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url.params["symbol"] == "ITC:NSE"
        assert request.url.params["apikey"] == "secret"
        return httpx.Response(
            200,
            json={
                "symbol": "ITC", "exchange": "NSE", "currency": "INR",
                "datetime": "2026-09-24 09:45:00",
                "open": "410.10",
                "high": "422.25",
                "low": "409.50",
                "close": "420.25",
                "volume": "123456",
                "is_market_open": True,
            },
        )

    provider = RealMarketDataProvider(api_key="secret", client=client(handler))
    first = provider.quote("ITC")
    second = provider.quote("ITC")

    assert first == second
    assert len(calls) == 1
    assert first.price == first.close
    assert first.market_timestamp == datetime(2026, 9, 24, 9, 45, tzinfo=UTC)
    assert first.provider == "Twelve Data"
    assert first.mock is False
    assert first.delay_seconds is not None


def test_live_history_is_oldest_first_and_preserves_candle_provenance():
    def handler(_request):
        return httpx.Response(
            200,
            json={
                "meta": {"symbol": "ITC", "exchange": "NSE", "currency": "INR"},
                "values": [
                    {
                        "datetime": "2026-09-22",
                        "open": "10",
                        "high": "12",
                        "low": "9",
                        "close": "11",
                        "volume": "100",
                    },
                    {
                        "datetime": "2026-09-23",
                        "open": "11",
                        "high": "13",
                        "low": "10",
                        "close": "12",
                        "volume": "110",
                    },
                ]
            },
        )

    provider = RealMarketDataProvider(api_key="secret", client=client(handler))
    assert provider.history("ITC", 2) == [11.0, 12.0]
    candle = provider.candles("ITC", 2)[0]
    assert candle["provider"] == "Twelve Data"
    assert candle["timestamp"] == "2026-09-21T18:30:00+00:00"


def test_live_market_provider_fails_closed_without_credentials():
    provider = RealMarketDataProvider(api_key="", client=client(lambda _: None))
    with pytest.raises(ProviderError, match="API_KEY"):
        provider.quote("ITC")
    with pytest.raises(ValueError, match="DATA_MODE"):
        market_provider("invalid")


def test_live_research_maps_fundamentals_and_deduplicates_news():
    def market_handler(request):
        endpoint = request.url.path
        if endpoint == "/income_statement":
            payload = {
                "income_statement": [
                    {
                        "revenue": {"total_revenue": 1000},
                        "net_income": {"net_income_value": 100},
                    }
                ]
            }
        elif endpoint == "/statistics":
            payload = {"valuations_metrics": {"trailing_eps": 5, "trailing_pe": 20}}
        else:
            payload = {"name": "ITC Limited", "sector": "Consumer Defensive"}
        return httpx.Response(200, json=payload)

    article = {
        "title": "ITC reports an update",
        "url": "https://publisher.test/story",
        "publishedAt": recent(26),
        "description": "A factual description.",
        "source": {"name": "Publisher"},
    }

    def news_handler(_request):
        return httpx.Response(200, json={"status": "ok", "articles": [article, article]})

    provider = RealResearchProvider(
        twelve_key="twelve",
        news_key="news",
        market_client=client(market_handler),
        news_client=client(news_handler),
    )
    fundamentals = FundamentalAnalysis.model_validate(provider.fundamentals("ITC"))
    news = NewsAnalysis.model_validate(provider.news("ITC"))

    assert "Revenue: 1000" in fundamentals.earnings_summary
    assert fundamentals.sources[0].provider == "Twelve Data"
    assert len(news.stories) == 1
    assert news.stories[0].publisher == "Publisher"
    assert news.stories[0].source_reference == "https://publisher.test/story"


def test_provider_errors_do_not_expose_api_keys():
    def handler(_request):
        return httpx.Response(401, json={"status": "error", "message": "bad secret"})

    provider = RealMarketDataProvider(api_key="do-not-log", client=client(handler))
    with pytest.raises(ProviderError) as caught:
        provider.quote("ITC")
    assert "do-not-log" not in str(caught.value)


def test_provider_rejection_never_propagates_hostile_remote_message():
    secret = "credential-that-must-not-escape"
    hostile = f"request failed for apikey={secret} <script>alert(1)</script>"
    market = RealMarketDataProvider(
        api_key=secret,
        client=client(lambda _: httpx.Response(200, json={"status": "error", "message": hostile})),
    )
    with pytest.raises(ProviderError) as caught:
        market.quote("ITC")
    assert secret not in str(caught.value)
    assert "script" not in str(caught.value)

    research = RealResearchProvider(
        twelve_key="twelve",
        news_key=secret,
        market_client=client(lambda _: httpx.Response(200, json={})),
        news_client=client(lambda _: httpx.Response(200, json={"status": "error", "message": hostile})),
    )
    with pytest.raises(ProviderError) as caught:
        research.news("ITC")
    assert secret not in str(caught.value)
    assert "script" not in str(caught.value)


def test_news_discards_active_and_credentialed_source_urls():
    articles = [
        {
            "title": "Injected source",
            "url": "javascript:alert(document.domain)",
            "publishedAt": recent(26),
            "description": "<img src=x onerror=alert(1)>",
            "source": {"name": "<script>publisher</script>"},
        },
        {
            "title": "Credentialed source",
            "url": "https://user:password@publisher.test/story",
            "publishedAt": recent(25),
            "source": {"name": "Publisher"},
        },
    ]
    provider = RealResearchProvider(
        twelve_key="twelve",
        news_key="news",
        market_client=client(lambda _: httpx.Response(200, json={})),
        news_client=client(lambda _: httpx.Response(200, json={"status": "ok", "articles": articles})),
    )
    result = provider.news("ITC")
    assert len(result["stories"]) == 2
    assert all(story["source_reference"] == "" for story in result["stories"])
    # Text remains data. React renders these values as text nodes, not HTML.
    assert result["stories"][0]["summary"].startswith("<img")


def test_empty_history_and_remote_news_error_fail_closed():
    empty_market = RealMarketDataProvider(
        api_key="secret", client=client(lambda _: httpx.Response(200, json={"values": []}))
    )
    with pytest.raises(ProviderError, match="no historical candles"):
        empty_market.history("HDFCLIFE")

    research = RealResearchProvider(
        twelve_key="twelve",
        news_key="news",
        market_client=client(lambda _: httpx.Response(200, json={})),
        news_client=client(
            lambda _: httpx.Response(
                200, json={"status": "error", "code": "rateLimited", "message": "slow down"}
            )
        ),
    )
    with pytest.raises(ProviderError, match="rejected request"):
        research.news("HDFCLIFE")


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"datetime": "2026-09-24 09:45:00"},
        {"datetime": "2026-09-24 09:45:00", "close": "NaN"},
        {"datetime": "2026-09-24 09:45:00", "close": "-1"},
    ],
)
def test_malformed_live_quotes_fail_as_sanitized_provider_errors(payload):
    provider = RealMarketDataProvider(
        api_key="secret", client=client(lambda _: httpx.Response(200, json=payload))
    )
    with pytest.raises(ProviderError, match="invalid quote"):
        provider.quote("ITC")


def test_malformed_candle_and_news_shapes_fail_closed():
    market = RealMarketDataProvider(
        api_key="secret",
        client=client(lambda _: httpx.Response(200, json={"meta": {"symbol": "ITC", "exchange": "NSE", "currency": "INR"}, "values": [{"datetime": "bad"}]})),
    )
    with pytest.raises(ProviderError, match="invalid historical candle"):
        market.history("ITC")

    research = RealResearchProvider(
        twelve_key="twelve",
        news_key="news",
        market_client=client(lambda _: httpx.Response(200, json={})),
        news_client=client(lambda _: httpx.Response(200, json=[])),
    )
    with pytest.raises(ProviderError, match="rejected request"):
        research.news("ITC")


def test_missing_live_research_credentials_fail_closed():
    provider = RealResearchProvider(
        twelve_key="",
        news_key="",
        market_client=client(lambda _: None),
        news_client=client(lambda _: None),
    )
    with pytest.raises(ProviderError, match="TWELVE_DATA_API_KEY"):
        provider.fundamentals("HDFCLIFE")
    with pytest.raises(ProviderError, match="NEWS_API_KEY"):
        provider.news("HDFCLIFE")


@pytest.mark.parametrize("status", [400, 401, 403, 404, 500, 502, 503])
def test_twelve_http_failure_matrix_fails_closed(status):
    provider = RealMarketDataProvider(
        api_key="secret",
        client=client(lambda _: httpx.Response(status, text="<html>untrusted error</html>")),
    )
    with pytest.raises(ProviderError) as caught:
        provider.quote("ITC")
    assert "untrusted error" not in str(caught.value)


@pytest.mark.parametrize("error_type", [httpx.ReadTimeout, httpx.ConnectError])
def test_twelve_transport_failure_matrix_fails_closed(error_type):
    request = httpx.Request("GET", "https://provider.test/quote")

    def fail(_request):
        raise error_type("provider unavailable", request=request)

    provider = RealMarketDataProvider(api_key="secret", client=client(fail))
    with pytest.raises(ProviderError):
        provider.quote("ITC")


def test_twelve_rate_limit_exhaustion_is_bounded_and_fails_closed(monkeypatch):
    calls = 0

    def limited(_request):
        nonlocal calls
        calls += 1
        return httpx.Response(429, json={"message": "slow down"})

    monkeypatch.setattr("time.sleep", lambda _seconds: None)
    provider = RealMarketDataProvider(api_key="secret", client=client(limited))
    with pytest.raises(ProviderError, match="rate limit exceeded"):
        provider.quote("ITC")
    assert calls == 4


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(400, text="bad"),
        httpx.Response(401, text="bad"),
        httpx.Response(403, text="bad"),
        httpx.Response(404, text="bad"),
        httpx.Response(429, text="bad"),
        httpx.Response(500, text="bad"),
        httpx.Response(502, text="bad"),
        httpx.Response(503, text="bad"),
        httpx.Response(200, text="not-json"),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"status": "ok", "articles": None}),
    ],
)
def test_news_response_matrix_fails_closed(response):
    provider = RealResearchProvider(
        twelve_key="twelve",
        news_key="news",
        market_client=client(lambda _: httpx.Response(200, json={})),
        news_client=client(lambda _: response),
    )
    with pytest.raises(ProviderError):
        provider.news("ITC")
