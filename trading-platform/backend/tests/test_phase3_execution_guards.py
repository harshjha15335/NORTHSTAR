"""Approval freshness and read-only real-data boundaries; no external calls."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm import sessionmaker
from test_independent_safety import MutableMarket, proposal_fields, save_proposal, zero_costs

from app import database as db
from app.agents import DecisionAgent
from app.schemas import TradeProposal, now
from app.services import ExecutionService


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'phase3.sqlite').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    db.initialize()
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "mode": "APPROVAL", "market_data_provider": "live"}
    yield
    engine.dispose()


@pytest.mark.parametrize("offset", [-901, 60])
def test_approval_rejects_expired_or_future_proposal(isolated_db, offset):
    service = ExecutionService(MutableMarket())
    proposal_id = save_proposal()
    assert service.execute(proposal_id)["status"] == "PENDING_APPROVAL"
    with db.transaction() as session:
        proposal = session.get(db.TradeProposal, proposal_id)
        proposal.data = {**proposal.data, "timestamp": (now() + timedelta(seconds=offset)).isoformat()}
    result = service.execute(proposal_id, approved=True)
    assert result["status"] == "REJECTED"
    assert any(c["name"] == "fresh_proposal" and c["status"] == "FAIL" for c in result["risk"]["checks"])
    with db.Session() as session:
        assert session.query(db.Order).count() == session.query(db.Fill).count() == 0
        assert session.get(db.StrategyConfig, 1).cash == Decimal(5000)


def test_approval_uses_changed_price_for_paper_fill(isolated_db):
    zero_costs()
    market = MutableMarket()
    service = ExecutionService(market)
    proposal_id = save_proposal()
    assert service.execute(proposal_id)["status"] == "PENDING_APPROVAL"
    market.price = Decimal("423")
    assert service.execute(proposal_id, approved=True)["status"] == "FILLED"
    with db.Session() as session:
        order = session.query(db.Order).one()
        assert order.data["price"] == "423"
        assert session.get(db.StrategyConfig, 1).cash == Decimal("4577")
        assert session.get(db.Position, "ITC").average_cost == Decimal("423")
        assert service._broker.get_account()["broker"] == "paper"


def test_model_cannot_extend_proposal_lifetime():
    class FutureTimestampProvider:
        def propose(self, evidence):
            return TradeProposal.model_validate(proposal_fields(timestamp=now() + timedelta(days=365)))

    before = now()
    proposal = DecisionAgent().decide(
        FutureTimestampProvider(), {"symbol": "ITC", "cycle_id": "cycle-independent", "source_ids": []}
    )
    assert before <= proposal.timestamp <= now()


def test_live_backtest_filters_exchange_dates_and_preserves_provenance(isolated_db, monkeypatch):
    from datetime import UTC, datetime

    from app import main

    class CandleMarket:
        def candles(self, symbol, days):
            start = datetime(2024, 12, 31, 18, 30, tzinfo=UTC)
            return [
                {"timestamp": (start + timedelta(days=i)).isoformat(), "close": 100 + i,
                 "source": "Fixture live-provider response"}
                for i in range(150)
            ]

    monkeypatch.setattr(main.runtime, "market", CandleMarket())
    monkeypatch.setattr(main.settings, "data_mode", "live")
    result = main.backtest(main.BacktestRequest(start_date="2025-01-01", end_date="2025-04-01"))
    assert result["mock"] is False
    assert result["data_mode"] == "LIVE"
    assert result["source"] == "Fixture live-provider response"
    assert result["period"]["effective_period"]["observations"] == 91
    assert result["period"]["effective_period"]["first_candle"].startswith("2024-12-31")
    assert "Synthetic history" not in result["weaknesses"]


def test_live_backtest_provider_failure_returns_503_without_fallback(isolated_db, monkeypatch):
    from fastapi.testclient import TestClient

    from app import main
    from app.market_data import ProviderError

    class UnavailableMarket:
        def candles(self, symbol, days):
            raise ProviderError("provider error containing private request details")

    monkeypatch.setattr(main.runtime, "market", UnavailableMarket())
    monkeypatch.setattr(main.settings, "data_mode", "live")
    response = TestClient(main.app).post("/api/backtests/run", json={})
    assert response.status_code == 503
    assert response.json() == {"detail": "Historical provider unavailable; backtest not run"}
