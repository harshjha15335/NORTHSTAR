from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import database as db
from app import main
from app.agents import XAIProvider
from app.portfolio import StrategyCapitalLedger
from app.scheduler import scheduler


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'api_test.sqlite').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    db.initialize()
    yield TestClient(main.app)
    scheduler.remove_all_jobs()
    engine.dispose()


def test_approve_nonexistent_proposal_returns_404(client):
    response = client.post("/api/proposals/non-existent-id-12345/approve")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_reject_nonexistent_proposal_returns_404(client):
    response = client.post("/api/proposals/non-existent-id-12345/reject")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_reject_non_pending_proposal_returns_409(client):
    with db.transaction() as session:
        session.add(
            db.TradeProposal(
                id="resolved-proposal-1",
                status="FILLED",
                data={"symbol": "ITC", "action": "BUY"},
            )
        )
    response = client.post("/api/proposals/resolved-proposal-1/reject")
    assert response.status_code == 409
    assert "No pending approval found" in response.json()["detail"]


def test_xai_provider_strips_markdown_code_fences():
    class DummyClient:
        def post(self, url, headers=None, json=None):
            class DummyResponse:
                status_code = 200
                headers = {}

                def raise_for_status(self):
                    pass

                def json(self):
                    return {
                        "choices": [
                            {
                                "message": {
                                    "content": "```json\n"
                                    + '{"cycle_id":"c1","symbol":"ITC","action":"HOLD","confidence":"0.8",'
                                    + '"current_price":"420","proposed_quantity":0,"estimated_order_value":"0",'
                                    + '"maximum_entry_price":"424.2","thesis":"T","why_now":"W",'
                                    + '"fundamental_view":"F","technical_view":"T","news_view":"N",'
                                    + '"quant_view":"Q","portfolio_context":"P","bull_case":"B",'
                                    + '"base_case":"B","bear_case":"B","supporting_factors":["S"],'
                                    + '"major_risks":["R"],"entry_conditions":["E"],'
                                    + '"invalidation_conditions":["I"],"expected_holding_period":"H",'
                                    + '"source_ids":["s1"]}\n```'
                                }
                            }
                        ]
                    }

            return DummyResponse()

    provider = XAIProvider(client=DummyClient())
    provider_settings = main.settings.model_copy(update={"xai_api_key": "test-key"})
    import app.agents
    orig = app.agents.settings
    app.agents.settings = provider_settings
    try:
        proposal = provider.propose({"cycle_id": "c1", "symbol": "ITC", "source_ids": ["s1"]})
        assert proposal.symbol == "ITC"
        assert proposal.action == "HOLD"
    finally:
        app.agents.settings = orig


def test_portfolio_ledger_safe_with_zero_cost():
    ledger = StrategyCapitalLedger()

    class MockMarket:
        def quote(self, symbol):
            from app.schemas import Observation

            return Observation(symbol=symbol, price=Decimal(100))

    class MockPosition:
        symbol = "ITC"
        average_cost = Decimal(0)
        quantity = 5
        thesis = "Test"
        invalidation = []

    class MockSession:
        def get(self, model, key):
            class MockConfig:
                cash = Decimal(1000)
                realized_pnl = Decimal(0)
                config = {"strategy_capital": "1000"}

            return MockConfig()

        def scalars(self, query):
            class MockScalars:
                def __init__(self, items):
                    self.items = items
                def all(self):
                    return self.items

            if "positions" in str(query):
                return MockScalars([MockPosition()])
            return MockScalars([])

    result, positions = ledger.portfolio(MockSession(), MockMarket())
    assert positions[0]["percentage_pnl"] == "0"
    assert result["total_portfolio_value"] == "1500"


def test_api_settings_validation_rejects_invalid_inputs(client):
    # Missing confirm
    res = client.put("/api/settings", json={"confirm": False, "strategy_capital": 5000})
    assert res.status_code == 400

    # Negative capital
    res = client.put(
        "/api/settings",
        json={"confirm": True, "strategy_capital": -100, "mode": "PAPER", "universe": ["ITC"]},
    )
    assert res.status_code == 422

    # Invalid symbol in universe
    res = client.put(
        "/api/settings",
        json={"confirm": True, "strategy_capital": 5000, "mode": "PAPER", "universe": ["INVALID_SYM"]},
    )
    assert res.status_code == 422


def test_backtest_invalid_inputs(client):
    # Invalid symbol
    res = client.post("/api/backtests/run", json={"symbol": "UNKNOWN"})
    assert res.status_code in (400, 422)

    # Period too short (< 90 days)
    res = client.post(
        "/api/backtests/run",
        json={"symbol": "ITC", "strategy": "sma_20_50", "start_date": "2025-01-01", "end_date": "2025-01-10"},
    )
    assert res.status_code == 400
    assert "historical period" in res.json()["detail"].lower()
