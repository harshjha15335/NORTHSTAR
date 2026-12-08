"""Rule-based policy, sizing, agent replay and its API; no external calls."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from test_autonomous_exits import isolated_db  # noqa: F401  (fixture)

from app import database as db
from app.agents import DecisionAgent, RuleBasedProvider
from app.costs import estimate
from app.main import app
from app.orchestrator import Runtime
from app.replay import replay
from app.schemas import StrategyConfig
from app.strategy import buy_quantity, signal_from_closes, trend_signal


@pytest.mark.parametrize(
    ("sma20", "sma50", "close", "momentum", "expected"),
    [(105, 100, 110, 0.02, "ENTER"), (105, 100, 110, -0.01, "NONE"), (95, 100, 101, 0.02, "NONE"),
     (105, 100, 99, 0.02, "EXIT")],
)
def test_trend_signal(sma20, sma50, close, momentum, expected):
    assert trend_signal(sma20, sma50, close, momentum) == expected


def test_signal_needs_history():
    assert signal_from_closes([100.0] * 50) == "NONE"
    assert signal_from_closes([100 + i for i in range(60)]) == "ENTER"


def test_buy_quantity_respects_order_cap_after_slippage_and_cash_reserve():
    config = StrategyConfig(strategy_capital=Decimal(100000))
    # 10 shares at 1000 would be 10,005 after 5 bps slippage, over the 10,000 order cap.
    assert buy_quantity(Decimal(1000), config, Decimal(100000)) == 9
    assert buy_quantity(Decimal(1000), StrategyConfig(), Decimal(5000)) == 0  # ₹500 cap < one share
    # Cash just above the 10% reserve limits the order.
    assert buy_quantity(Decimal(1000), config, Decimal(13000)) == 2


def evidence(price, held=0, cash="100000", sma20=105, sma50=100, momentum=0.02):
    return {
        "cycle_id": "c", "symbol": "INFY", "quote": {"price": str(price)}, "source_ids": ["market-INFY"],
        "technical": {"daily_trend": "UPTREND", "moving_averages": {"sma_20": sma20, "sma_50": sma50},
                      "momentum": {"return_20_sessions": momentum}},
        "positions": [{"symbol": "INFY", "quantity": held}] if held else [],
        "portfolio": {"available_cash": cash},
    }


def test_rule_provider_proposals_pass_decision_validation():
    provider = RuleBasedProvider(StrategyConfig(strategy_capital=Decimal(100000)))
    buy = DecisionAgent().decide(provider, evidence(Decimal(1000)))
    assert buy.action == "BUY" and buy.proposed_quantity == 9
    hold = DecisionAgent().decide(provider, evidence(Decimal(1000), held=9))
    assert hold.action == "HOLD" and hold.proposed_quantity == 0
    sell = DecisionAgent().decide(provider, evidence(Decimal(90), held=9))
    assert sell.action == "SELL" and sell.proposed_quantity == 9
    too_small = DecisionAgent().decide(RuleBasedProvider(StrategyConfig()), evidence(Decimal(1000), cash="5000"))
    assert too_small.action == "NO_ACTION"


def test_runtime_cycle_with_rule_provider(isolated_db):  # noqa: F811
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "llm_provider": "rules"}
    result = Runtime().run_agent_cycle()
    assert result["status"] == "COMPLETED"
    assert all(o["status"] in ("FILLED", "NO_ACTION", "HOLD", "REJECTED") for o in result["outcomes"])


def rise_then_fall():
    # 60 rising sessions to arm the trend entry, then a steady 1% daily decline.
    closes = [100 * 1.005**i for i in range(60)]
    closes += [closes[-1] * 0.99**i for i in range(1, 40)]
    return closes


def test_slow_decline_exits_on_trend_before_the_stop():
    config = StrategyConfig(strategy_capital=Decimal(100000), take_profit_percentage=None, max_holding_days=None)
    assert replay(rise_then_fall(), config)["trade_log"][0]["reason"] == "SIGNAL_EXIT"


def test_replay_enters_on_trend_and_stop_loss_exits():
    config = StrategyConfig(strategy_capital=Decimal(100000), take_profit_percentage=None, max_holding_days=None)
    rise = [100 * 1.005**i for i in range(60)]
    result = replay(rise + [rise[-1] * 0.88] * 5, config)  # 12% gap down
    assert result["trades"] == 1
    assert result["trade_log"][0]["reason"] == "STOP_LOSS"
    assert Decimal(result["max_drawdown"]) < Decimal(".02")  # 10% order cap keeps losses small
    # Ledger: final value equals capital plus realized P&L of closed trades.
    realized = sum(Decimal(t["realized_pnl"]) for t in result["trade_log"])
    assert abs(Decimal(result["final_value"]) - (Decimal(100000) + realized)) < Decimal("0.05")


def test_replay_fees_match_cost_model():
    config = StrategyConfig(strategy_capital=Decimal(100000), max_holding_days=None)
    result = replay(rise_then_fall(), config)
    trade = result["trade_log"][0]
    sell_fees = estimate("SELL", Decimal(trade["exit_price"]), trade["quantity"], StrategyConfig(slippage_bps=0)).fees
    assert Decimal(result["fees_paid"]) > sell_fees > 0


def test_replay_small_capital_cannot_buy_expensive_stock():
    result = replay([1000 * 1.005**i for i in range(80)], StrategyConfig())
    assert result["trades"] == 0 and Decimal(result["total_return"]) == 0


def test_replay_rejects_bad_input():
    with pytest.raises(ValueError):
        replay([100.0] * 10, StrategyConfig())
    with pytest.raises(ValueError):
        replay([100.0] * 60 + [0.0], StrategyConfig())


def test_backtest_api_runs_agent_replay(isolated_db):  # noqa: F811
    client = TestClient(app)
    response = client.post("/api/backtests/run", json={
        "symbol": "ITC", "strategy": "agent_rules", "start_date": "2025-01-01", "end_date": "2025-06-01",
        "prices": rise_then_fall(),
    }, headers={"Origin": "http://127.0.0.1:5174"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["strategy"] == "agent_rules" and "average_exposure" in body
    assert body["benchmark_return"] == body["buy_and_hold_return"]


def test_reentry_cooldown_blocks_rebuy_after_sell(isolated_db):  # noqa: F811
    from test_independent_safety import MutableMarket, save_proposal

    from app.services import ExecutionService

    service = ExecutionService(MutableMarket("420.25"))
    assert service.execute(save_proposal())["status"] == "FILLED"
    assert service.execute(save_proposal(action="SELL", maximum_entry_price="420.25"))["status"] == "FILLED"
    rebuy = service.execute(save_proposal())
    assert rebuy["status"] == "REJECTED"
    failed = {c["name"] for c in rebuy["risk"]["checks"] if c["status"] != "PASS"}
    assert failed == {"reentry_cooldown"}
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "reentry_cooldown_days": None}
    assert service.execute(save_proposal())["status"] == "FILLED"


def test_replay_cooldown_prevents_same_week_rebuy():
    rise = [100 * 1.004**i for i in range(120)]
    hold30 = StrategyConfig(strategy_capital=Decimal(100000), take_profit_percentage=None)
    churn = replay(rise, hold30.model_copy(update={"reentry_cooldown_days": None}))
    calm = replay(rise, hold30)
    gaps = [b["entry_session"] - a["exit_session"] for a, b in zip(calm["trade_log"], calm["trade_log"][1:])]
    churn_gaps = [b["entry_session"] - a["exit_session"] for a, b in zip(churn["trade_log"], churn["trade_log"][1:])]
    assert gaps and min(gaps) >= 4  # 5 calendar days is at least 4 sessions at 7/5 days each
    assert min(churn_gaps) == 1  # without a cooldown, the holding-period exit is bought back next session
    assert Decimal(calm["fees_paid"]) < Decimal(churn["fees_paid"])
