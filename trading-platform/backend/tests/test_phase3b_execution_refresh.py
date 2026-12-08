"""Paper approval must bypass the research quote cache and fail closed."""
from decimal import Decimal

import httpx
import pytest
from test_independent_safety import save_proposal, zero_costs
from test_phase3_execution_guards import isolated_db  # noqa: F401

from app import database as db
from app.market_data import ProviderError, RealMarketDataProvider
from app.schemas import now
from app.services import ExecutionService


@pytest.mark.parametrize("new_price,expected", [("423", "FILLED"), ("440", "REJECTED"), (None, "UNAVAILABLE")])
@pytest.mark.usefixtures("isolated_db")
def test_paper_approval_fetches_p2_even_with_cached_p1(new_price, expected):
    zero_costs()
    calls = []

    def respond(request):
        calls.append(request)
        price = "420" if len(calls) == 1 else new_price
        if price is None:
            return httpx.Response(503, json={"message": "unavailable"})
        return httpx.Response(200, json={
            "symbol": "ITC", "exchange": "NSE", "currency": "INR",
            "datetime": now().isoformat(), "open": price, "high": price,
            "low": price, "close": price, "volume": "1", "is_market_open": True,
        })

    market = RealMarketDataProvider(api_key="fixture", client=httpx.Client(
        base_url="https://provider.test", transport=httpx.MockTransport(respond),
    ))
    service = ExecutionService(market)
    proposal_id = save_proposal()
    assert service.execute(proposal_id)["status"] == "PENDING_APPROVAL"
    assert market.quote("ITC").price == Decimal("420")
    assert len(calls) == 1
    if expected == "UNAVAILABLE":
        with pytest.raises(ProviderError):
            service.execute(proposal_id, approved=True)
    else:
        assert service.execute(proposal_id, approved=True)["status"] == expected
    assert len(calls) == 2
    with db.Session() as session:
        fills = session.query(db.Fill).count()
        assert fills == (1 if expected == "FILLED" else 0)
        assert session.get(db.StrategyConfig, 1).cash == Decimal("4577" if fills else "5000")
