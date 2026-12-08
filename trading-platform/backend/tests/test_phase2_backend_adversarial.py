"""Regression tests found during the Phase 2 adversarial backend audit."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import sessionmaker
from test_independent_safety import zero_costs

from app import database as db
from app import main
from app.quant import QuantEngine, moving_average, technical
from app.schemas import Observation, TradeProposal
from app.services import ExecutionService, record


class FixedMarket:
    def __init__(self, price="420.25"):
        self.price = Decimal(price)

    def quote(self, symbol):
        return Observation(symbol=symbol, price=self.price)


def proposal(proposal_id="phase2-proposal", **changes):
    values = {
        "proposal_id": proposal_id,
        "cycle_id": "phase2-cycle",
        "symbol": "ITC",
        "action": "BUY",
        "confidence": "0.90",
        "current_price": "420.25",
        "proposed_quantity": 1,
        "estimated_order_value": "420.25",
        "maximum_entry_price": "425",
        "thesis": "Test",
        "why_now": "Test",
        "fundamental_view": "Test",
        "technical_view": "Test",
        "news_view": "Test",
        "quant_view": "Test",
        "portfolio_context": "Test",
        "bull_case": "Test",
        "base_case": "Test",
        "bear_case": "Test",
        "supporting_factors": [],
        "major_risks": [],
        "entry_conditions": [],
        "invalidation_conditions": [],
        "expected_holding_period": "Test",
        "source_ids": [],
    }
    values.update(changes)
    return TradeProposal.model_validate(values)


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'phase2.sqlite').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    db.initialize()
    yield
    engine.dispose()


def save(item, status="PROPOSED"):
    with db.transaction() as session:
        record(
            session,
            db.TradeProposal,
            item.model_dump(mode="json"),
            key=item.proposal_id,
            status=status,
        )


def test_valid_explicit_approval_executes_once_in_paper_broker(isolated_db):
    zero_costs()
    service = ExecutionService(FixedMarket())
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "mode": "APPROVAL"}
    item = proposal()
    save(item)

    assert service.execute(item.proposal_id)["status"] == "PENDING_APPROVAL"
    assert service.execute(item.proposal_id, approved=True)["status"] == "FILLED"

    with db.Session() as session:
        assert session.query(db.Order).count() == 1
        assert session.query(db.Fill).count() == 1
        assert session.get(db.StrategyConfig, 1).cash == Decimal("4579.750000")


@pytest.mark.parametrize("workers", [2, 5, 10])
def test_concurrent_approvals_have_one_terminal_winner(isolated_db, workers):
    service = ExecutionService(FixedMarket())
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "mode": "APPROVAL"}
    item = proposal(f"concurrent-{workers}")
    save(item, "PENDING_APPROVAL")

    def approve():
        try:
            return service.execute(item.proposal_id, approved=True)["status"]
        except ValueError:
            return "LOST_RACE"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda _: approve(), range(workers)))

    assert results.count("FILLED") == 1
    assert results.count("LOST_RACE") == workers - 1
    with db.Session() as session:
        assert session.query(db.Order).count() == 1
        assert session.query(db.Fill).count() == 1
        assert session.get(db.Position, "ITC").quantity == 1


def test_concurrent_approve_reject_has_one_terminal_transition(isolated_db, monkeypatch):
    service = ExecutionService(FixedMarket())
    monkeypatch.setattr(main.runtime, "execution", service)
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "mode": "APPROVAL"}
    item = proposal("approve-reject-race")
    save(item, "PENDING_APPROVAL")

    def approve():
        try:
            return main.approve(item.proposal_id)["status"]
        except HTTPException as error:
            return error.status_code

    def reject():
        try:
            return main.reject(item.proposal_id)["status"]
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = [pool.submit(approve), pool.submit(reject)]
        outcomes = [future.result() for future in outcomes]

    assert 409 in outcomes
    assert any(result in ("FILLED", "REJECTED") for result in outcomes)
    with db.Session() as session:
        row = session.get(db.TradeProposal, item.proposal_id)
        assert row.status in ("FILLED", "REJECTED")
        assert session.query(db.Order).count() <= 1
        assert session.query(db.Fill).count() <= 1


def test_restart_recovers_cycle_lock_and_preserves_kill_switch(isolated_db):
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.cycle_active = 1
        strategy.kill_switch = 1
        record(session, db.AgentCycle, {"status": "RUNNING"}, key="interrupted-cycle")

    db.initialize()

    with db.Session() as session:
        strategy = session.get(db.StrategyConfig, 1)
        cycle = session.get(db.AgentCycle, "interrupted-cycle")
        assert strategy.cycle_active == 0
        assert strategy.kill_switch == 1
        assert cycle.data["status"] == "FAILED"
        assert "restarted" in cycle.data["error"]


@pytest.mark.parametrize(
    "payload",
    [None, [], "", " ", 0, -1, {"mode": "autonomous"}, {"unexpected": "field"}],
)
def test_settings_malformed_models_fail_validation_without_mutation(isolated_db, payload):
    before = None
    with db.Session() as session:
        before = dict(session.get(db.StrategyConfig, 1).config)
    with pytest.raises((ValidationError, TypeError)):
        main.SettingsUpdate.model_validate(payload)
    with db.Session() as session:
        assert session.get(db.StrategyConfig, 1).config == before


def test_fractional_decimal_round_trip_has_no_binary_float_drift(isolated_db):
    market = FixedMarket("0.10")
    service = ExecutionService(market)
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {
            **strategy.config,
            "max_single_order_percentage": "1",
            "max_position_percentage": "1",
            "minimum_cash_reserve_percentage": "0",
            "max_trades_per_day": 100,
        }
    for index in range(10):
        item = proposal(
            f"decimal-{index}",
            current_price="0.10",
            estimated_order_value="0.10",
            maximum_entry_price="0.11",
        )
        save(item)
        assert service.execute(item.proposal_id)["status"] == "FILLED"
    with db.Session() as session:
        strategy = session.get(db.StrategyConfig, 1)
        position = session.get(db.Position, "ITC")
        assert strategy.cash == Decimal("4999.000000")
        assert position.quantity == 10
        assert position.average_cost == Decimal("0.100000")


def test_technical_indicators_match_independent_windows_and_reject_bad_history():
    prices = [float(value) for value in range(1, 202)]
    result = technical(prices)
    assert result["moving_averages"]["sma_20"] == sum(prices[-20:]) / 20
    assert result["moving_averages"]["sma_50"] == sum(prices[-50:]) / 50
    assert result["moving_averages"]["sma_200"] == sum(prices[-200:]) / 200
    assert result["momentum"]["return_20_sessions"] == prices[-1] / prices[-21] - 1
    assert result["support_levels"] == [min(prices[-20:])]
    assert result["resistance_levels"] == [max(prices[-20:])]
    assert moving_average(prices, 20) == sum(prices[-20:]) / 20
    with pytest.raises(ValueError, match="200 valid positive"):
        technical([100.0] * 199)


def test_backtest_flat_market_independent_expectations():
    result = QuantEngine().backtest([100.0] * 120)
    assert result["number_of_trades"] == 0
    assert result["total_return"] == 0
    assert result["benchmark_return"] == 0
    assert result["max_drawdown"] == 0
    assert set(result["equity_curve"]) == {1.0}


def test_database_enables_wal_and_foreign_keys(isolated_db):
    with db.engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar().lower() == "wal"
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_autonomous_database_tamper_still_fails_closed(isolated_db):
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "mode": "AUTONOMOUS"}
    item = proposal("tampered-autonomous")
    save(item)
    outcome = ExecutionService(FixedMarket()).execute(item.proposal_id)
    assert outcome["status"] == "REJECTED"
    assert any(
        check["name"] in ("mode", "live_trading") and check["status"] == "FAIL"
        for check in outcome["risk"]["checks"]
    )
    with db.Session() as session:
        assert session.query(db.Order).count() == 0


@pytest.mark.parametrize("value", [0, 1, "false", "true", None, [], {}])
def test_kill_switch_requires_a_strict_json_boolean(value):
    with pytest.raises(ValidationError):
        main.KillSwitchRequest.model_validate({"enabled": value})
