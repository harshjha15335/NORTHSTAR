from datetime import UTC, datetime

import httpx
import pytest

from app.market_data import ProviderError, RealMarketDataProvider, market_provider
from app.research import RealResearchProvider
from app.research_schemas import FundamentalAnalysis, NewsAnalysis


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
                "symbol": "ITC",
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
        "publishedAt": "2026-09-23T10:00:00Z",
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
