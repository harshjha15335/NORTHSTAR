"""Automatic exits, sell exemptions and NSE-hours scheduling; no external calls."""

from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker
from test_independent_safety import MutableMarket, save_proposal, zero_costs

from app import database as db
from app import orchestrator
from app.exits import exit_trigger
from app.market_hours import nse_session_open
from app.risk import RiskEngine
from app.scheduler import should_skip
from app.schemas import StrategyConfig, TradeProposal, now
from app.services import ExecutionService

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'exits.sqlite').as_posix()}")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    db.initialize()
    yield
    engine.dispose()


def position(cost="100", peak=None, opened_days_ago=0):
    return SimpleNamespace(
        symbol="ITC", quantity=1, average_cost=Decimal(cost),
        peak_price=Decimal(peak) if peak else None,
        opened_at=now() - timedelta(days=opened_days_ago),
    )


@pytest.mark.parametrize(
    ("price", "peak", "days", "expected"),
    [
        ("95", None, 0, "STOP_LOSS"),
        ("95.01", None, 0, None),
        ("110", None, 0, "TAKE_PROFIT"),
        ("109.99", None, 0, None),
        ("100", None, 30, "MAX_HOLDING_PERIOD"),
    ],
)
def test_default_exit_rules(price, peak, days, expected):
    trigger = exit_trigger(position(peak=peak, opened_days_ago=days), Decimal(price), StrategyConfig(), now())
    assert (trigger[0] if trigger else None) == expected


def test_trailing_stop_only_protects_gains():
    config = StrategyConfig(trailing_stop_percentage=Decimal(".04"), take_profit_percentage=None)
    assert exit_trigger(position(peak="108"), Decimal("103.68"), config, now())[0] == "TRAILING_STOP"
    assert exit_trigger(position(peak="108"), Decimal("103.69"), config, now()) is None
    # A peak below cost never arms the trailing stop; the plain stop-loss covers losses.
    assert exit_trigger(position(peak="99"), Decimal("96"), config, now()) is None


def test_disabled_rules_never_trigger():
    config = StrategyConfig(stop_loss_percentage=None, take_profit_percentage=None, max_holding_days=None)
    assert exit_trigger(position(opened_days_ago=400), Decimal("1"), config, now()) is None


def test_sells_are_exempt_from_loss_drawdown_and_trade_count_but_buys_are_not():
    quote = MutableMarket("100").quote("ITC")
    context = {
        "config": StrategyConfig(), "cash": Decimal(4900), "deployed": Decimal(100),
        "positions": {"ITC": 1}, "kill_switch": False, "daily_trades": 99,
        "daily_loss": Decimal(".5"), "drawdown": Decimal(".5"), "broker_healthy": True,
        "broker_verified": True, "ledger_consistent": True, "duplicate": False, "already_ordered": False,
    }
    common = dict(cycle_id="c", symbol="ITC", confidence=1, current_price=100, proposed_quantity=1,
                  estimated_order_value=100, maximum_entry_price=100, thesis="t", why_now="t",
                  fundamental_view="t", technical_view="t", news_view="t", quant_view="t",
                  portfolio_context="t", bull_case="t", base_case="t", bear_case="t",
                  supporting_factors=[], major_risks=[], entry_conditions=[],
                  invalidation_conditions=[], expected_holding_period="t", source_ids=[])
    sell = RiskEngine().evaluate(TradeProposal(action="SELL", **common), quote, context)
    assert sell.passed, [c for c in sell.checks if c.status != "PASS"]
    buy = RiskEngine().evaluate(TradeProposal(action="BUY", **common), quote, context)
    failed = {c.name for c in buy.checks if c.status != "PASS"}
    assert {"daily_loss", "drawdown", "max_daily_trades"} <= failed
    # The kill switch still blocks a sell.
    halted = RiskEngine().evaluate(TradeProposal(action="SELL", **common), quote, {**context, "kill_switch": True})
    assert not halted.passed


def run_cycle(monkeypatch, market):
    runtime = orchestrator.Runtime()
    runtime.market = market
    runtime.execution = ExecutionService(market)
    monkeypatch.setattr(orchestrator.MarketScanner, "scan", lambda self, universe, market: [])
    return runtime.run_agent_cycle()


def test_cycle_stop_loss_sells_whole_position_and_records_loss(isolated_db, monkeypatch):
    zero_costs()
    market = MutableMarket("420.25")
    service = ExecutionService(market)
    assert service.execute(save_proposal(proposed_quantity=1))["status"] == "FILLED"
    with db.Session() as session:
        held = session.get(db.Position, "ITC")
        assert held.opened_at is not None and held.peak_price == Decimal("420.25")
    market.price = Decimal("399")  # about -5.06%
    result = run_cycle(monkeypatch, market)
    assert result["status"] == "COMPLETED"
    exit_outcome = result["outcomes"][0]
    assert exit_outcome["exit_rule"] == "STOP_LOSS" and exit_outcome["status"] == "FILLED"
    with db.Session() as session:
        assert session.get(db.Position, "ITC") is None
        strategy = session.get(db.StrategyConfig, 1)
        assert strategy.realized_pnl == Decimal("-21.25")
        assert strategy.cash == Decimal("4978.75")
        events = [e.data["event_type"] for e in session.query(db.AuditEvent).all()]
        assert "EXIT_TRIGGERED" in events


def test_cycle_tracks_peak_and_holds_inside_bands(isolated_db, monkeypatch):
    market = MutableMarket("420.25")
    assert ExecutionService(market).execute(save_proposal())["status"] == "FILLED"
    market.price = Decimal("440")
    result = run_cycle(monkeypatch, market)
    assert result["outcomes"] == []
    with db.Session() as session:
        assert session.get(db.Position, "ITC").peak_price == Decimal("440")


def test_exit_is_queued_not_executed_in_approval_mode(isolated_db, monkeypatch):
    market = MutableMarket("420.25")
    assert ExecutionService(market).execute(save_proposal())["status"] == "FILLED"
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.config = {**strategy.config, "mode": "APPROVAL"}
    market.price = Decimal("470")
    result = run_cycle(monkeypatch, market)
    assert result["outcomes"][0]["status"] == "PENDING_APPROVAL"
    with db.Session() as session:
        assert session.get(db.Position, "ITC").quantity == 1


def test_migration_adds_exit_columns_to_existing_database(tmp_path, monkeypatch):
    engine = db.make_engine(f"sqlite:///{(tmp_path / 'old.sqlite').as_posix()}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE positions (symbol VARCHAR PRIMARY KEY, quantity INTEGER, "
            "average_cost NUMERIC(20, 6), thesis VARCHAR, invalidation JSON)"
        )
        connection.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)")
        connection.exec_driver_sql("INSERT INTO alembic_version VALUES ('0001')")
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "Session", sessionmaker(engine, expire_on_commit=False))
    db.Base.metadata.create_all(engine)  # other 0001 tables; positions already exists
    db.initialize()
    columns = {c["name"] for c in sa.inspect(engine).get_columns("positions")}
    assert {"opened_at", "peak_price"} <= columns
    engine.dispose()


@pytest.mark.parametrize(
    ("local", "expected"),
    [
        (datetime(2026, 12, 7, 9, 14, tzinfo=IST), False),  # Monday before open
        (datetime(2026, 12, 7, 9, 15, tzinfo=IST), True),
        (datetime(2026, 12, 7, 15, 30, tzinfo=IST), True),
        (datetime(2026, 12, 7, 15, 31, tzinfo=IST), False),
        (datetime(2026, 12, 5, 11, 0, tzinfo=IST), False),  # Saturday
    ],
)
def test_nse_session_hours(local, expected):
    assert nse_session_open(local) is expected


def test_scheduler_skips_only_live_cycles_outside_hours():
    closed = datetime(2026, 12, 5, 11, 0, tzinfo=IST)
    assert should_skip(StrategyConfig(), "live", closed)
    assert not should_skip(StrategyConfig(), "mock", closed)
    assert not should_skip(StrategyConfig(trading_hours_only=False), "live", closed)


def test_listed_nse_holidays_are_closed_and_are_weekdays():
    from app.market_hours import nse_holidays

    holidays = nse_holidays()
    assert holidays, "holiday file failed to load"
    assert all(day.weekday() < 5 for day in holidays), "a listed holiday falls on a weekend; check the date"
    republic_day = datetime(2026, 1, 26, 11, 0, tzinfo=IST)  # Monday
    assert not nse_session_open(republic_day)
    assert nse_session_open(datetime(2026, 1, 27, 11, 0, tzinfo=IST))
    assert should_skip(StrategyConfig(), "live", republic_day)
