"""Adversarial checks of contracts that can lead to an order."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import sessionmaker

from app import database as db
from app.orchestrator import Runtime
from app.risk import RiskEngine
from app.schemas import Observation, StrategyConfig, TradeProposal, now
from app.services import ExecutionService, record


def proposal_fields(**overrides):
    fields = {
        "cycle_id": "cycle-independent",
        "symbol": "ITC",
        "action": "BUY",
        "confidence": "1.00",
        "current_price": "420.25",
        "proposed_quantity": 1,
        "estimated_order_value": "420.25",
        "maximum_entry_price": "425",
        "thesis": "Synthetic scenario",
        "why_now": "Synthetic scenario",
        "fundamental_view": "mock",
        "technical_view": "mock",
        "news_view": "mock",
        "quant_view": "mock",
        "portfolio_context": "mock",
        "bull_case": "mock",
        "base_case": "mock",
        "bear_case": "mock",
        "supporting_factors": [],
        "major_risks": [],
        "entry_conditions": [],
        "invalidation_conditions": [],
        "expected_holding_period": "mock",
        "source_ids": [],
    }
    fields.update(overrides)
    return fields


@pytest.mark.parametrize("quantity", [-1, 0.5, "2", True])
def test_model_cannot_create_invalid_buy_quantity(quantity):
    with pytest.raises(ValidationError):
        TradeProposal.model_validate(proposal_fields(proposed_quantity=quantity))


def test_model_rejects_unexpected_fields_and_preserves_decimal_price():
    with pytest.raises(ValidationError):
        TradeProposal.model_validate(proposal_fields(broker_order={"side": "BUY"}))
    proposal = TradeProposal.model_validate(proposal_fields())
    assert proposal.current_price == Decimal("420.25")
    assert isinstance(proposal.current_price, Decimal)


def risk_context(**overrides):
    context = {
        "config": StrategyConfig(),
        "cash": Decimal(5000),
        "deployed": Decimal(0),
        "positions": {},
        "kill_switch": False,
        "daily_trades": 0,
        "daily_loss": Decimal(0),
        "drawdown": Decimal(0),
        "duplicate": False,
        "already_ordered": False,
        "broker_healthy": True,
        "broker_verified": True,
        "ledger_consistent": True,
    }
    context.update(overrides)
    return context


def failed_checks(proposal=None, observation=None, context=None):
    proposal = proposal or TradeProposal.model_validate(proposal_fields())
    observation = observation or Observation(symbol="ITC", price=Decimal("420.25"))
    result = RiskEngine().evaluate(proposal, observation, context or risk_context())
    return result, {check.name for check in result.checks if check.status != "PASS"}


def test_high_confidence_cannot_override_oversized_order_or_forged_value():
    proposal = TradeProposal.model_validate(
        proposal_fields(proposed_quantity=2, estimated_order_value="0.01", confidence="1")
    )
    result, failures = failed_checks(proposal=proposal)
    assert not result.passed
    assert "max_order" in failures


@pytest.mark.parametrize(
    ("changes", "expected_failure"),
    [
        ({"proposed_quantity": 0}, "quantity"),
        ({"symbol": "UNAPPROVED"}, "allowlist"),
        ({"current_price": "1"}, "price_deviation"),
        ({"confidence": "0"}, "confidence"),
    ],
)
def test_untrusted_proposals_fail_deterministic_checks(changes, expected_failure):
    result, failures = failed_checks(
        proposal=TradeProposal.model_validate(proposal_fields(**changes))
    )
    assert not result.passed
    assert expected_failure in failures


def test_untrusted_instrument_stale_quote_and_kill_fail_closed():
    quote = Observation(
        symbol="ITC",
        price=Decimal("420.25"),
        instrument="NSE_FUTURE",
        market_timestamp=now() - timedelta(minutes=10),
    )
    result, failures = failed_checks(observation=quote, context=risk_context(kill_switch=True))
    assert not result.passed
    assert {"instrument", "fresh_market_data", "kill_switch"} <= failures


def test_unknown_broker_state_and_duplicate_order_fail_closed():
    result, failures = failed_checks(
        context=risk_context(broker_verified=False, already_ordered=True, duplicate=True)
    )
    assert not result.passed
    assert {"broker_verified", "idempotency", "no_duplicate_pending"} <= failures


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'safety.sqlite').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    db.initialize()
    yield
    engine.dispose()


def zero_costs():
    """Exact-arithmetic ledger tests run without simulated charges or slippage."""
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "simulate_costs": False}


class MutableMarket:
    def __init__(self, price="420.25"):
        self.price = Decimal(price)

    def quote(self, symbol):
        return Observation(symbol=symbol, price=self.price)


def save_proposal(**changes):
    proposal = TradeProposal.model_validate(proposal_fields(**changes))
    with db.Session.begin() as session:
        record(
            session,
            db.TradeProposal,
            proposal.model_dump(mode="json"),
            key=proposal.proposal_id,
        )
    return proposal.proposal_id


def test_decimal_buy_sell_fills_reconcile_strategy_cash(isolated_db):
    zero_costs()
    market = MutableMarket("420.25")
    service = ExecutionService(market)
    buy = save_proposal()
    assert service.execute(buy)["status"] == "FILLED"
    with db.Session() as session:
        strategy = session.get(db.StrategyConfig, 1)
        position = session.get(db.Position, "ITC")
        assert strategy.cash == Decimal("4579.750000")
        assert position.quantity == 1
        assert position.average_cost == Decimal("420.250000")
    market.price = Decimal("450.25")
    sell = save_proposal(
        action="SELL",
        current_price="450.25",
        maximum_entry_price="455",
        estimated_order_value="450.25",
    )
    assert service.execute(sell)["status"] == "FILLED"
    with db.Session() as session:
        strategy = session.get(db.StrategyConfig, 1)
        assert strategy.cash == Decimal("5030.000000")
        assert strategy.realized_pnl == Decimal("30.000000")
        assert session.get(db.Position, "ITC") is None
        assert session.query(db.Fill).count() == 2


def test_weighted_cost_and_partial_sale_reconcile_decimal_ledger(isolated_db):
    zero_costs()
    market = MutableMarket("400.10")
    service = ExecutionService(market)
    first = save_proposal(
        current_price="400.10",
        maximum_entry_price="405",
        estimated_order_value="400.10",
    )
    assert service.execute(first)["status"] == "FILLED"
    market.price = Decimal("420.30")
    second = save_proposal(
        current_price="420.30",
        maximum_entry_price="425",
        estimated_order_value="420.30",
    )
    assert service.execute(second)["status"] == "FILLED"
    market.price = Decimal("430.50")
    sell = save_proposal(
        action="SELL",
        current_price="430.50",
        maximum_entry_price="435",
        estimated_order_value="430.50",
    )
    assert service.execute(sell)["status"] == "FILLED"
    with db.Session() as session:
        strategy = session.get(db.StrategyConfig, 1)
        position = session.get(db.Position, "ITC")
        assert position.quantity == 1
        assert position.average_cost == Decimal("410.200000")
        assert strategy.cash == Decimal("4610.100000")
        assert strategy.realized_pnl == Decimal("20.300000")
        assert strategy.cash + position.average_cost == Decimal(5000) + strategy.realized_pnl


def test_unknown_outcome_stays_durable_and_blocks_retry(isolated_db, monkeypatch):
    service = ExecutionService(MutableMarket())
    proposal_id = save_proposal()

    def timeout(_order):
        raise TimeoutError("Outcome not known")

    monkeypatch.setattr(service._broker, "place_order", timeout)
    assert service.execute(proposal_id)["status"] == "UNKNOWN"
    with pytest.raises(ValueError, match="already resolved"):
        service.execute(proposal_id)
    with db.Session() as session:
        assert session.query(db.Order).one().status == "UNKNOWN"
        assert session.query(db.Fill).count() == 0
        assert session.get(db.StrategyConfig, 1).cash == Decimal("5000.000000")


def test_broker_rejection_keeps_cash_and_positions_unchanged(isolated_db, monkeypatch):
    service = ExecutionService(MutableMarket())
    proposal_id = save_proposal()
    monkeypatch.setattr(
        service._broker, "place_order", lambda _order: (_ for _ in ()).throw(ValueError("Rejected"))
    )
    assert service.execute(proposal_id)["status"] == "REJECTED"
    with db.Session() as session:
        assert session.query(db.Order).one().status == "REJECTED"
        assert session.query(db.Fill).count() == 0
        assert session.query(db.Position).count() == 0
        assert session.get(db.StrategyConfig, 1).cash == Decimal("5000.000000")


def test_unknown_order_blocks_new_symbols_until_reconciled(isolated_db, monkeypatch):
    service = ExecutionService(MutableMarket())
    original = save_proposal()
    normal_place_order = service._broker.place_order
    monkeypatch.setattr(
        service._broker,
        "place_order",
        lambda _order: (_ for _ in ()).throw(TimeoutError()),
    )
    assert service.execute(original)["status"] == "UNKNOWN"
    monkeypatch.setattr(service._broker, "place_order", normal_place_order)
    new_proposal = save_proposal(
        symbol="HDFCLIFE", current_price="420.25", maximum_entry_price="425"
    )
    outcome = service.execute(new_proposal)
    assert outcome["status"] == "REJECTED"
    failed = {item["name"] for item in outcome["risk"]["checks"] if item["status"] != "PASS"}
    assert "broker_verified" in failed


def test_kill_switch_state_blocks_order_without_changing_holdings(isolated_db):
    proposal_id = save_proposal()
    with db.transaction() as session:
        session.get(db.StrategyConfig, 1).kill_switch = 1
    outcome = ExecutionService(MutableMarket()).execute(proposal_id)
    assert outcome["status"] == "REJECTED"
    with db.Session() as session:
        assert session.query(db.Order).count() == 0
        assert session.query(db.Position).count() == 0


def test_two_sessions_cannot_fill_same_proposal_twice(isolated_db):
    proposal_id = save_proposal()
    market = MutableMarket()

    def attempt():
        try:
            return ExecutionService(market).execute(proposal_id)["status"]
        except ValueError:
            return "ALREADY_RESOLVED"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(outcomes) == ["ALREADY_RESOLVED", "FILLED"]
    with db.Session() as session:
        assert session.query(db.Order).count() == 1
        assert session.query(db.Fill).count() == 1


def test_two_processes_cannot_fill_same_proposal_twice(isolated_db):
    proposal_id = save_proposal()
    worker = (
        "from app.services import ExecutionService; "
        "from app.market_data import MockMarketDataProvider; "
        "import sys; "
        "\ntry: print(ExecutionService(MockMarketDataProvider()).execute(sys.argv[1])['status'])"
        "\nexcept ValueError: print('ALREADY_RESOLVED')"
    )
    env = os.environ.copy()
    env["DATABASE_URL"] = str(db.engine.url)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", worker, proposal_id],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    output = [process.communicate(timeout=20) for process in processes]
    assert all(process.returncode == 0 for process in processes), output
    assert sorted(out.strip() for out, _ in output) == ["ALREADY_RESOLVED", "FILLED"]
    with db.Session() as session:
        assert session.query(db.Order).count() == 1
        assert session.query(db.Fill).count() == 1


def test_approval_rechecks_changed_price_and_cash(isolated_db):
    market = MutableMarket()
    service = ExecutionService(market)
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "mode": "APPROVAL"}
    proposal_id = save_proposal()
    assert service.execute(proposal_id)["status"] == "PENDING_APPROVAL"
    market.price = Decimal("490.25")
    with db.transaction() as session:
        session.get(db.StrategyConfig, 1).cash = Decimal(100)
    outcome = service.execute(proposal_id, approved=True)
    assert outcome["status"] == "REJECTED"
    failures = {check["name"] for check in outcome["risk"]["checks"] if check["status"] != "PASS"}
    assert {"price_deviation", "sufficient_cash"} <= failures
    with db.Session() as session:
        assert session.query(db.Order).count() == 0


def test_approval_rechecks_kill_switch(isolated_db):
    service = ExecutionService(MutableMarket())
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "mode": "APPROVAL"}
    proposal_id = save_proposal()
    assert service.execute(proposal_id)["status"] == "PENDING_APPROVAL"
    with db.transaction() as session:
        session.get(db.StrategyConfig, 1).kill_switch = 1
    outcome = service.execute(proposal_id, approved=True)
    assert outcome["status"] == "REJECTED"
    failures = {check["name"] for check in outcome["risk"]["checks"] if check["status"] != "PASS"}
    assert "kill_switch" in failures
    with db.Session() as session:
        assert session.query(db.Order).count() == 0


def test_daily_loss_uses_previous_close_before_first_intraday_snapshot(isolated_db):
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.cash = Decimal(4800)
        strategy.realized_pnl = Decimal(-200)
        record(
            session,
            db.PortfolioSnapshot,
            {"total_portfolio_value": "5000"},
            timestamp=now() - timedelta(days=1),
        )
        record(
            session,
            db.PortfolioSnapshot,
            {"total_portfolio_value": "4800"},
            timestamp=now(),
        )
    with db.Session() as session:
        context = ExecutionService(MutableMarket()).context(session)
    assert context["ledger_consistent"]
    assert context["daily_loss"] == Decimal("0.04")


def test_malicious_ai_cannot_change_assigned_symbol_or_send_order(isolated_db):
    class MaliciousAI:
        def propose(self, evidence):
            return TradeProposal.model_validate(
                proposal_fields(cycle_id=evidence["cycle_id"], symbol="UNAPPROVED")
            )

    runtime = Runtime()
    runtime.ai = MaliciousAI()
    result = runtime.run_agent_cycle()
    assert result["status"] == "COMPLETED"
    assert all(outcome["status"] == "NO_ACTION" for outcome in result["outcomes"])
    with db.Session() as session:
        assert session.query(db.Order).count() == 0
        events = [event.data["event_type"] for event in session.query(db.AuditEvent).all()]
        assert "AI_DECISION_INVALID" in events


def test_persistent_cycle_lock_rejects_second_cycle(isolated_db):
    with db.transaction() as session:
        session.get(db.StrategyConfig, 1).cycle_active = 1
    with pytest.raises(ValueError, match="already active"):
        Runtime().run_agent_cycle()
    with db.Session() as session:
        assert session.query(db.AgentCycle).count() == 0


def test_two_processes_cannot_start_same_cycle(isolated_db):
    worker = (
        "from app.orchestrator import Runtime; "
        "import sys; "
        "\ntry: print(Runtime().run_agent_cycle(sys.argv[1])['status'])"
        "\nexcept ValueError: print('DUPLICATE')"
    )
    env = os.environ.copy()
    env["DATABASE_URL"] = str(db.engine.url)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    cycle_id = "independent-concurrent-cycle"
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", worker, cycle_id],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    output = [process.communicate(timeout=30) for process in processes]
    assert all(process.returncode == 0 for process in processes), output
    assert sorted(out.strip() for out, _ in output) == ["COMPLETED", "DUPLICATE"]
    with db.Session() as session:
        assert session.query(db.AgentCycle).count() == 1


def test_news_provider_failure_leaves_no_order(isolated_db):
    from app.research import MockResearchProvider

    class FailingNews:
        def fundamentals(self, symbol):
            return MockResearchProvider().fundamentals(symbol)

        def news(self, symbol):
            raise TimeoutError("News source unavailable")

    runtime = Runtime()
    runtime.research = FailingNews()
    result = runtime.run_agent_cycle()
    assert result["status"] == "COMPLETED"
    assert all(outcome["status"] == "NO_ACTION" for outcome in result["outcomes"])
    with db.Session() as session:
        assert session.query(db.Order).count() == 0


def test_market_scanner_failure_releases_cycle_lock_without_order(isolated_db):
    runtime = Runtime()
    runtime.market.history = lambda *_args, **_kwargs: (_ for _ in ()).throw(TimeoutError())
    result = runtime.run_agent_cycle()
    assert result["status"] == "FAILED"
    with db.Session() as session:
        assert session.get(db.StrategyConfig, 1).cycle_active == 0
        assert session.query(db.Order).count() == 0


@pytest.mark.parametrize(
    "fill",
    [
        None,
        {},
        {"status": "FILLED", "quantity": True, "price": "420.25", "fees": "0", "slippage": "0"},
        {"status": "FILLED", "quantity": 1, "price": "420.25", "fees": "5", "slippage": "0"},
    ],
)
def test_malformed_or_unsupported_fill_preserves_unknown_intent(isolated_db, monkeypatch, fill):
    service = ExecutionService(MutableMarket())
    proposal_id = save_proposal()
    monkeypatch.setattr(service._broker, "place_order", lambda _order: fill)
    assert service.execute(proposal_id)["status"] == "UNKNOWN"
    with db.Session() as session:
        assert session.query(db.Order).one().status == "UNKNOWN"
        assert session.query(db.Fill).count() == 0
        assert session.get(db.StrategyConfig, 1).cash == Decimal(5000)


def test_risk_exception_never_reaches_broker(isolated_db, monkeypatch):
    service = ExecutionService(MutableMarket())
    proposal_id = save_proposal()
    calls = []
    monkeypatch.setattr(service._broker, "place_order", lambda order: calls.append(order))

    def broken_risk(*_args):
        raise RuntimeError("risk unavailable")

    monkeypatch.setattr(service.risk, "evaluate", broken_risk)
    with pytest.raises(RuntimeError):
        service.execute(proposal_id)
    assert calls == []
    with db.Session() as session:
        assert session.query(db.Order).count() == 0


def test_database_failure_never_reaches_broker(isolated_db, monkeypatch):
    service = ExecutionService(MutableMarket())
    proposal_id = save_proposal()
    calls = []
    monkeypatch.setattr(service._broker, "place_order", lambda order: calls.append(order))

    def broken_transaction():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(db, "transaction", broken_transaction)
    with pytest.raises(RuntimeError):
        service.execute(proposal_id)
    assert calls == []


def test_llm_timeout_produces_no_orders(isolated_db):
    class OfflineAI:
        def propose(self, evidence):
            raise TimeoutError("provider unavailable")

    runtime = Runtime()
    runtime.ai = OfflineAI()
    result = runtime.run_agent_cycle()
    assert all(outcome["status"] == "NO_ACTION" for outcome in result["outcomes"])
    with db.Session() as session:
        assert session.query(db.Order).count() == 0


def test_http_configuration_and_origin_boundaries(isolated_db, monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    monkeypatch.setattr(main, "configure", lambda _runtime: None)
    client = TestClient(main.app)
    assert (
        client.post("/api/cycles/run", headers={"Origin": "https://untrusted.example"}).status_code
        == 403
    )
    config = client.get("/api/settings").json()
    assert client.put("/api/settings", json=config).status_code == 400
    assert (
        client.put(
            "/api/settings", json={**config, "mode": "AUTONOMOUS", "confirm": True}
        ).status_code
        == 400
    )
    assert client.post("/api/kill-switch", json={"enabled": True}).status_code == 200
    assert client.post("/api/cycles/run").status_code == 409
    assert client.get("/api/dashboard").json()["kill_switch"] is True
    assert client.get("/api/dashboard", headers={"Host": "untrusted.example"}).status_code == 400


def test_allocation_change_is_not_reported_as_investment_return(isolated_db, monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    monkeypatch.setattr(main, "configure", lambda _runtime: None)
    with db.transaction() as session:
        record(session, db.PortfolioSnapshot, {"total_portfolio_value": "5000"})
    client = TestClient(main.app)
    config = client.get("/api/settings").json()
    assert (
        client.put(
            "/api/settings", json={**config, "strategy_capital": "4000", "confirm": True}
        ).status_code
        == 200
    )
    dashboard = client.get("/api/dashboard").json()
    assert Decimal(dashboard["portfolio"]["today_pnl"]) == 0
    assert dashboard["analytics"]["total_return"] == 0
    with db.Session() as session:
        context = ExecutionService(MutableMarket()).context(session)
        assert context["drawdown"] == 0
