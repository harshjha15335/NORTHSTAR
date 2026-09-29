import httpx
import pytest

from app.market_data import ProviderError, RealMarketDataProvider, TTLCache
from app.research import RealResearchProvider
from app.research_schemas import NewsAnalysis
from app.schemas import now


@pytest.mark.parametrize('change', [
    {'symbol': 'RELIANCE'}, {'exchange': 'NYSE'}, {'currency': 'USD'},
    {'high': '1'}, {'volume': '-1'}, {'volume': '1.5'},
])
def test_live_quote_rejects_wrong_identity_or_impossible_values(change):
    payload = dict(symbol='INFY', exchange='NSE', currency='INR',
                   datetime='2026-09-25T10:00:00Z', open='1000', high='1010',
                   low='990', close='1000', volume='20', is_market_open=False)
    payload.update(change)
    client = httpx.Client(base_url='https://provider.test', transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json=payload)))
    with pytest.raises(ProviderError):
        RealMarketDataProvider(api_key='fixture', client=client).quote('INFY')


def test_cache_expiry_does_not_resurrect_failed_or_cross_symbol_data():
    cache = TTLCache()
    assert cache.get_or_load(('quote', 'INFY'), 30, lambda: 'infy') == 'infy'
    assert cache.get_or_load(('quote', 'RELIANCE'), 30, lambda: 'reliance') == 'reliance'
    def failed():
        raise ProviderError('unavailable')
    with pytest.raises(ProviderError):
        cache.get_or_load(('quote', 'INFY'), -1, failed)


def test_hdfc_bank_news_is_not_strong_hdfc_life_evidence():
    articles = [dict(title=title, description='', url='https://publisher.test/' + str(i),
                     publishedAt=now().isoformat(), source={'name': 'Fixture'})
                for i, title in enumerate(['HDFC Bank results', 'HDFC Life results'])]
    client = httpx.Client(base_url='https://provider.test', transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json={'status': 'ok', 'articles': articles})))
    news = NewsAnalysis.model_validate(RealResearchProvider(news_key='fixture', news_client=client).news('HDFCLIFE'))
    assert news.stories[0].importance == 0
    assert news.stories[1].importance > 0
    assert all(story.event_at is None for story in news.stories)
