"""The supported-symbol registry drives settings validation, mock data and news relevance."""

import httpx
import pytest
from pydantic import ValidationError
from test_autonomous_exits import isolated_db  # noqa: F401  (fixture)

from app import database as db
from app.orchestrator import Runtime
from app.research import RealResearchProvider
from app.schemas import StrategyConfig
from app.universe import DEFAULT_UNIVERSE, SUPPORTED


def test_default_universe_is_unchanged_and_supported():
    assert StrategyConfig().universe == DEFAULT_UNIVERSE
    assert set(DEFAULT_UNIVERSE) <= SUPPORTED.keys()


def test_any_registered_symbol_is_accepted_and_unknown_rejected():
    assert StrategyConfig(universe=["TCS", "SBIN"]).universe == ["TCS", "SBIN"]
    with pytest.raises(ValidationError):
        StrategyConfig(universe=["TCS", "NOTREAL"])


def test_full_universe_mock_cycle_completes(isolated_db):  # noqa: F811
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "universe": list(SUPPORTED)}
    result = Runtime().run_agent_cycle()
    assert result["status"] == "COMPLETED"
    assert {o["symbol"] for o in result["outcomes"]} == set(SUPPORTED)
    assert all(o["status"] != "UNAVAILABLE" for o in result["outcomes"])


@pytest.mark.parametrize(
    ("symbol", "headline", "direct"),
    [
        ("SBIN", "SBI raises deposit rates", True),
        ("SBIN", "Sbiotech launches product", False),
        ("ITC", "Switch maker raises prices", False),
        ("ITC", "ITC hotels demerger update", True),
        ("LT", "Larsen & Toubro wins order", True),
    ],
)
def test_news_relevance_matches_whole_words_only(symbol, headline, direct):
    from datetime import UTC, datetime, timedelta

    article = {"title": headline, "url": "https://publisher.test/a",
               "publishedAt": (datetime.now(UTC) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "source": {"name": "Publisher"}}
    news = httpx.Client(transport=httpx.MockTransport(
        lambda _r: httpx.Response(200, json={"status": "ok", "articles": [article]})), base_url="https://n.test")
    provider = RealResearchProvider(twelve_key="t", news_key="n", market_client=news, news_client=news)
    story = provider.news(symbol)["stories"][0]
    assert story["investor_relevance"].startswith("DIRECT" if direct else "UNVERIFIED")
