"""Paper-fill charges and slippage; amounts worked by hand from app/costs.py rates."""

from decimal import Decimal

from test_autonomous_exits import isolated_db  # noqa: F401  (fixture)
from test_independent_safety import MutableMarket, save_proposal

from app import database as db
from app.costs import estimate
from app.risk import RiskEngine
from app.schemas import StrategyConfig, TradeProposal
from app.services import ExecutionService


def test_buy_estimate_includes_slippage_stt_exchange_and_stamp_duty():
    cost = estimate("BUY", Decimal("420.25"), 1, StrategyConfig())
    # 5 bps slippage: 420.25 + 0.210125 -> 420.46
    assert cost.price == Decimal("420.46")
    assert cost.breakdown == {"brokerage": "0.00", "stt": "0.42", "exchange": "0.01", "sebi": "0.00",
                              "stamp_duty": "0.06", "dp_charge": "0.00", "gst": "0.00"}
    assert cost.fees == Decimal("0.49")
    assert cost.cash_change("BUY") == Decimal("-420.95")


def test_sell_estimate_includes_depository_charge_and_gst():
    cost = estimate("SELL", Decimal("420.25"), 1, StrategyConfig())
    assert cost.price == Decimal("420.04")
    # GST 18% of (exchange 0.01 + DP 13.50) = 2.43
    assert cost.breakdown["dp_charge"] == "13.50" and cost.breakdown["gst"] == "2.43"
    assert cost.fees == Decimal("16.36")
    assert cost.cash_change("SELL") == Decimal("403.68")


def test_brokerage_and_disabled_costs():
    with_brokerage = estimate("BUY", Decimal("100"), 2, StrategyConfig(brokerage_per_order=Decimal(20), slippage_bps=0))
    # 20 + STT 0.20 + exchange 0.01 + stamp 0.03 + GST 3.60 (18% of 20.01)
    assert with_brokerage.fees == Decimal("23.84")
    off = estimate("SELL", Decimal("100"), 2, StrategyConfig(simulate_costs=False))
    assert off.price == Decimal("100") and off.fees == 0 and off.cash_change("SELL") == Decimal(200)


def test_round_trip_books_fees_into_cost_basis_and_realized_pnl(isolated_db):  # noqa: F811
    service = ExecutionService(MutableMarket("420.25"))
    assert service.execute(save_proposal())["status"] == "FILLED"
    with db.Session() as session:
        assert session.get(db.StrategyConfig, 1).cash == Decimal("4579.05")
        assert session.get(db.Position, "ITC").average_cost == Decimal("420.95")
        fill = session.query(db.Fill).one().data
        assert fill["fees"] == "0.49" and fill["reference_price"] == "420.25"
    sell = save_proposal(action="SELL", maximum_entry_price="420.25")
    assert service.execute(sell)["status"] == "FILLED"
    with db.Session() as session:
        strategy = session.get(db.StrategyConfig, 1)
        # 4579.05 + 420.04 - 16.36; realized = 420.04 - 420.95 - 16.36
        assert strategy.cash == Decimal("4982.73")
        assert strategy.realized_pnl == Decimal("-17.27")
        assert strategy.cash - strategy.realized_pnl == Decimal(5000)


def proposal(action, price, quantity):
    return TradeProposal(
        cycle_id="c", symbol="ITC", action=action, confidence=1, current_price=price,
        proposed_quantity=quantity, estimated_order_value=Decimal(price) * quantity,
        maximum_entry_price=Decimal(price) * 2, thesis="t", why_now="t", fundamental_view="t",
        technical_view="t", news_view="t", quant_view="t", portfolio_context="t", bull_case="t",
        base_case="t", bear_case="t", supporting_factors=[], major_risks=[], entry_conditions=[],
        invalidation_conditions=[], expected_holding_period="t", source_ids=[],
    )


def context(cash, held=0):
    return {
        "config": StrategyConfig(minimum_cash_reserve_percentage=Decimal(".0001")), "cash": Decimal(cash),
        "deployed": Decimal(0), "positions": {"ITC": held} if held else {}, "kill_switch": False,
        "daily_trades": 0, "daily_loss": Decimal(0), "drawdown": Decimal(0), "broker_healthy": True,
        "broker_verified": True, "ledger_consistent": True, "duplicate": False, "already_ordered": False,
    }


def failed(result):
    return {c.name for c in result.checks if c.status != "PASS"}


def test_cash_check_includes_estimated_charges():
    quote = MutableMarket("100").quote("ITC")
    # 100.05 per share after slippage plus about 0.12 charges: 100 rupees is not enough.
    assert "sufficient_cash" in failed(RiskEngine().evaluate(proposal("BUY", "100", 1), quote, context("100")))
    assert "sufficient_cash" not in failed(RiskEngine().evaluate(proposal("BUY", "100", 1), quote, context("101")))


def test_sell_that_cannot_cover_its_own_charges_is_blocked():
    quote = MutableMarket("5").quote("ITC")
    # Proceeds about 5 rupees against a 13.50 + GST depository charge, with no cash on hand.
    result = RiskEngine().evaluate(proposal("SELL", "5", 1), quote, context("0", held=1))
    assert "sufficient_cash" in failed(result)


def test_agent_performance_groups_exits_and_counts_fees(isolated_db, monkeypatch):  # noqa: F811
    from test_autonomous_exits import run_cycle

    from app.performance import agent_performance

    market = MutableMarket("420.25")
    assert ExecutionService(market).execute(save_proposal())["status"] == "FILLED"
    market.price = Decimal("399")
    run_cycle(monkeypatch, market)  # stop loss
    with db.Session() as session:
        report = agent_performance(session)
    assert report["filled_orders"] == 2
    stop = report["exits_by_reason"]["STOP_LOSS"]
    assert stop["count"] == 1 and stop["losses"] == 1 and Decimal(stop["realized_pnl"]) < 0
    assert report["closed_trades"][0]["reason"] == "STOP_LOSS"
    # 0.49 buy charges plus sell charges at 398.80 after slippage
    assert Decimal(report["total_fees"]) == Decimal("0.49") + estimate("SELL", Decimal("399"), 1, StrategyConfig()).fees
    assert report["decisions"] == {"BUY": 1}


def test_universe_benchmark_compares_equal_weight_hold_with_strategy():
    from app.performance import universe_benchmark

    snapshots = [
        {"timestamp": "t0", "total_portfolio_value": "5000"},  # cycle-start snapshot: no prices
        {"timestamp": "t1", "total_portfolio_value": "5000", "benchmark_prices": {"ITC": "100", "INFY": "200", "TCS": "50"}},
        {"timestamp": "t2", "total_portfolio_value": "5100", "benchmark_prices": {"ITC": "110", "INFY": "180"}},
    ]
    result = universe_benchmark(snapshots)
    assert result["symbols"] == ["INFY", "ITC"]  # TCS missing at the end is left out
    # (1.10 + 0.90) / 2 - 1 = 0; strategy +2%
    assert Decimal(result["benchmark_return"]) == 0
    assert Decimal(result["strategy_return"]) == Decimal(".02")
    assert Decimal(result["excess_return"]) == Decimal(".02")
    assert universe_benchmark(snapshots[:2]) is None


def test_cycles_record_benchmark_prices(isolated_db, monkeypatch):  # noqa: F811
    from test_autonomous_exits import run_cycle

    from app.performance import universe_benchmark
    from app.services import rows

    market = MutableMarket("100")
    run_cycle(monkeypatch, market)
    market.price = Decimal("105")
    run_cycle(monkeypatch, market)
    with db.Session() as session:
        snapshots = list(reversed(rows(session, db.PortfolioSnapshot, None)))
    result = universe_benchmark(snapshots)
    assert result["symbols"] == sorted(StrategyConfig().universe)
    assert Decimal(result["benchmark_return"]) == Decimal(".05")
    assert Decimal(result["strategy_return"]) == 0  # all cash, no trades
