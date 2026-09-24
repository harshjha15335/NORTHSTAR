"""Generated financial invariants for the deterministic safety boundary."""

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from app.quant import metrics
from app.risk import RiskEngine
from app.schemas import Observation, StrategyConfig, TradeProposal


def proposal(price: Decimal, quantity: int, action: str = "BUY") -> TradeProposal:
    return TradeProposal(
        cycle_id="property-cycle",
        symbol="ITC",
        action=action,
        confidence=Decimal("1"),
        current_price=price,
        proposed_quantity=quantity,
        estimated_order_value=price * quantity,
        maximum_entry_price=price,
        thesis="generated",
        why_now="generated",
        fundamental_view="generated",
        technical_view="generated",
        news_view="generated",
        quant_view="generated",
        portfolio_context="generated",
        bull_case="generated",
        base_case="generated",
        bear_case="generated",
        supporting_factors=[],
        major_risks=[],
        entry_conditions=[],
        invalidation_conditions=[],
        expected_holding_period="generated",
        source_ids=[],
    )


def context(config: StrategyConfig, cash: Decimal, deployed: Decimal, held: int = 0):
    return {
        "config": config,
        "cash": cash,
        "deployed": deployed,
        "positions": {"ITC": held} if held else {},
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


money = st.decimals(min_value="0.01", max_value="10000", places=2, allow_nan=False)


@settings(max_examples=150, deadline=None)
@given(price=money, quantity=st.integers(min_value=1, max_value=500), deployed=money)
def test_risk_never_approves_exposure_beyond_isolated_capital(price, quantity, deployed):
    config = StrategyConfig(
        strategy_capital=Decimal(5000),
        max_single_order_percentage=Decimal(1),
        max_position_percentage=Decimal(1),
        minimum_cash_reserve_percentage=Decimal(0),
    )
    value = price * quantity
    result = RiskEngine().evaluate(
        proposal(price, quantity),
        Observation(symbol="ITC", price=price),
        context(config, max(Decimal(0), Decimal(5000) - deployed), deployed),
    )
    if deployed + value > config.strategy_capital:
        assert not result.passed
        assert next(c for c in result.checks if c.name == "strategy_capital").status == "FAIL"


@settings(max_examples=100, deadline=None)
@given(price=money, quantity=st.integers(min_value=1, max_value=500), held=st.integers(0, 499))
def test_risk_never_approves_short_sale(price, quantity, held):
    config = StrategyConfig(max_single_order_percentage=Decimal(1))
    result = RiskEngine().evaluate(
        proposal(price, quantity, "SELL"),
        Observation(symbol="ITC", price=price),
        context(config, Decimal(5000), price * held, held),
    )
    if quantity > held:
        assert not result.passed
        assert next(c for c in result.checks if c.name == "no_short_selling").status == "FAIL"


@settings(max_examples=100, deadline=None)
@given(price=money, quantity=st.integers(min_value=1, max_value=100))
def test_kill_switch_rejects_every_generated_order(price, quantity):
    config = StrategyConfig(max_single_order_percentage=Decimal(1), max_position_percentage=Decimal(1))
    state = context(config, Decimal(5000), Decimal(0))
    state["kill_switch"] = True
    result = RiskEngine().evaluate(
        proposal(price, quantity), Observation(symbol="ITC", price=price), state
    )
    assert not result.passed
    assert next(c for c in result.checks if c.name == "kill_switch").status == "FAIL"


@settings(max_examples=100, deadline=None)
@given(values=st.lists(st.floats(min_value=1, max_value=10000, allow_nan=False, allow_infinity=False), min_size=2, max_size=200))
def test_metrics_are_bounded_and_accounting_identity_holds(values):
    result = metrics([], values)
    assert 0 <= result["max_drawdown"] <= 1
    assert result["number_of_trades"] == result["winning_trades"] + result["losing_trades"]
    assert result["total_return"] == values[-1] / values[0] - 1
