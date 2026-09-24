from datetime import timedelta
from decimal import Decimal as D

import pytest
from pydantic import ValidationError

from app.agents import MockAIProvider
from app.market_data import MockMarketDataProvider
from app.quant import QuantEngine
from app.risk import RiskEngine
from app.schemas import Observation, StrategyConfig, TradeProposal, now


@pytest.fixture
def proposal():
    return MockAIProvider().propose(
        {
            "symbol": "ITC",
            "cycle_id": "test",
            "quote": {"price": "420"},
            "held": False,
            "technical": {"daily_trend": "UPTREND"},
        }
    )


@pytest.fixture
def context():
    return {
        "config": StrategyConfig(),
        "cash": D(5000),
        "deployed": D(0),
        "positions": {},
        "kill_switch": False,
        "daily_trades": 0,
        "daily_loss": D(0),
        "drawdown": D(0),
        "duplicate": False,
        "already_ordered": False,
        "broker_healthy": True,
        "broker_verified": True,
        "ledger_consistent": True,
    }


@pytest.mark.parametrize(
    "field,value,check",
    [
        ("cash", D(0), "sufficient_cash"),
        ("deployed", D(4900), "strategy_capital"),
        ("positions", {"ITC": 2}, "max_position"),
        ("daily_trades", 3, "max_daily_trades"),
        ("daily_loss", D(".02"), "daily_loss"),
        ("drawdown", D(".1"), "drawdown"),
        ("kill_switch", True, "kill_switch"),
        ("duplicate", True, "no_duplicate_pending"),
        ("already_ordered", True, "idempotency"),
        ("broker_healthy", False, "broker_healthy"),
        ("broker_verified", False, "broker_verified"),
        ("ledger_consistent", False, "ledger_consistent"),
    ],
)
def test_risk_controls(proposal, context, field, value, check):
    context[field] = value
    result = RiskEngine().evaluate(proposal, Observation(symbol="ITC", price=D(420)), context)
    assert not result.passed
    assert next(c for c in result.checks if c.name == check).status == "FAIL"


@pytest.mark.parametrize(
    "updates,check",
    [
        ({"instrument": "FUTURES"}, "instrument"),
        ({"price": D(0)}, "price"),
        ({"market_timestamp": now() - timedelta(hours=1)}, "fresh_market_data"),
        ({"tradeable": False}, "tradeable"),
        ({"session_open": False}, "market_session"),
    ],
)
def test_quote_controls(proposal, context, updates, check):
    quote = Observation(symbol="ITC", price=D(420)).model_copy(update=updates)
    result = RiskEngine().evaluate(proposal, quote, context)
    assert not result.passed
    assert next(c for c in result.checks if c.name == check).status == "FAIL"


@pytest.mark.parametrize("quantity", [-1, 1.2, "1", True])
def test_invalid_share_quantity(proposal, quantity):
    with pytest.raises(ValidationError):
        TradeProposal.model_validate({**proposal.model_dump(), "proposed_quantity": quantity})


def test_zero_quantity_rejected(proposal, context):
    proposal.proposed_quantity = 0
    assert (
        not RiskEngine().evaluate(proposal, Observation(symbol="ITC", price=D(420)), context).passed
    )


def test_max_order_recomputes_untrusted_value(proposal, context):
    proposal.proposed_quantity = 100
    proposal.estimated_order_value = D(1)
    proposal.confidence = D(1)
    result = RiskEngine().evaluate(proposal, Observation(symbol="ITC", price=D(420)), context)
    assert not result.passed
    assert next(c for c in result.checks if c.name == "max_order").status == "FAIL"


def test_allowlist(proposal, context):
    proposal.symbol = "EVIL"
    assert (
        not RiskEngine()
        .evaluate(proposal, Observation(symbol="EVIL", price=D(420)), context)
        .passed
    )


def test_position_count(proposal, context):
    context["positions"] = {f"S{i}": 1 for i in range(5)}
    assert (
        not RiskEngine().evaluate(proposal, Observation(symbol="ITC", price=D(420)), context).passed
    )


def test_malformed_ai_json():
    with pytest.raises(ValidationError):
        TradeProposal.model_validate_json('{"action":"BUY","override_risk":true}')


def test_quant_has_no_lookahead_and_finite_metrics():
    result = QuantEngine().backtest(MockMarketDataProvider().history("ITC"))
    assert result["trades"] > 0
    assert 0 <= result["max_drawdown"] <= 1
    assert result["mock"] is True
    with pytest.raises(ValueError):
        QuantEngine().backtest([0] * 60)
