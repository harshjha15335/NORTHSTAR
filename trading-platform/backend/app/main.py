from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import Field
from sqlalchemy import select
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

from . import database as db
from .config import settings
from .market_data import ProviderAccessError, ProviderError
from .orchestrator import runtime
from .performance import agent_performance, universe_benchmark
from .quant import QuantEngine, metrics
from .replay import replay
from .scheduler import configure, scheduler
from .schemas import (
    AgentControlRequest,
    KillSwitchRequest,
    SettingsUpdate,
    StrategyConfig,
    StrictModel,
    now,
)
from .services import audit, record, rows
from .universe import SUPPORTED


@asynccontextmanager
async def lifespan(app):
    db.initialize()
    with db.transaction() as session:
        audit(
            session,
            "SYSTEM_STARTED",
            "Paper research platform started; real-money trading disabled",
        )
        if not session.scalar(select(db.PortfolioSnapshot)):
            portfolio, _ = runtime.execution.ledger.portfolio(session, runtime.market)
            record(session, db.PortfolioSnapshot, portfolio)
    configure(runtime)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="NSE Paper Research & Trading", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "testserver", "backend"],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def protect_local_mutations(request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method in ("POST", "PUT", "DELETE", "PATCH")
        and origin
        and origin not in settings.cors_origins.split(",")
    ):
        return JSONResponse({"detail": "Untrusted request origin"}, status_code=403)
    return await call_next(request)


@app.get("/api/health")
def health():
    with db.Session() as session:
        session.get(db.StrategyConfig, 1)
    return {
        "status": "ok",
        "data_mode": settings.data_mode.upper(),
        "execution": "PAPER",
        "live_trading_available": False,
    }


@app.get("/api/settings")
def get_settings():
    with db.Session() as session:
        return session.get(db.StrategyConfig, 1).config


@app.put("/api/settings", responses={400: {"description": "Invalid or unconfirmed configuration"}, 409: {"description": "Cycle active"}})
def update_settings(request: SettingsUpdate):
    if not request.confirm:
        raise HTTPException(400, "Confirm configuration changes with confirm=true")
    if request.mode == "AUTONOMOUS":
        raise HTTPException(400, "Live autonomous trading is unavailable in this paper release")
    if request.llm_provider == "xai" and not settings.xai_api_key:
        raise HTTPException(400, "XAI_API_KEY is not configured")
    config = request.model_dump(mode="json", exclude={"confirm"})
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        if strategy.cycle_active:
            raise HTTPException(409, "Cannot modify settings during active cycle")
        positions = session.scalars(select(db.Position)).all()
        if any(p.symbol not in request.universe for p in positions):
            raise HTTPException(400, "Cannot remove an owned symbol from universe")
        allocation_changed = request.strategy_capital != Decimal(
            strategy.config["strategy_capital"]
        )
        if allocation_changed:
            if session.scalar(select(db.Order)):
                raise HTTPException(
                    400,
                    "Allocation is immutable after the first order; create a separate strategy database",
                )
            strategy.cash = request.strategy_capital
            for snapshot in session.scalars(select(db.PortfolioSnapshot)):
                snapshot.data = {**snapshot.data, "archived_allocation": True}
        strategy.config = config
        if allocation_changed:
            session.flush()
            portfolio, _ = runtime.execution.ledger.portfolio(session, runtime.market)
            record(session, db.PortfolioSnapshot, portfolio)
        audit(session, "SETTINGS_UPDATED", "User confirmed strategy configuration")
    configure(runtime)
    return config


@app.post("/api/kill-switch", responses={400: {"description": "Malformed request body"}})
def kill_switch(request: KillSwitchRequest):
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        strategy.kill_switch = int(request.enabled)
        for order in session.scalars(select(db.Order).where(db.Order.status == "PENDING")).all():
            if request.enabled:
                runtime.execution._broker.cancel_order(order.id)
                order.status = "CANCELLED"
        audit(
            session,
            "KILL_SWITCH_ENABLED" if request.enabled else "KILL_SWITCH_DISABLED",
            "New orders stopped; positions retained"
            if request.enabled
            else "User re-enabled paper execution",
        )
    return {"enabled": request.enabled}


def agent_state(strategy):
    scheduler_enabled = bool(strategy.config["scheduler_enabled"])
    cycle_active = bool(strategy.cycle_active)
    killed = bool(strategy.kill_switch)
    return {
        "scheduler_enabled": scheduler_enabled,
        "cycle_active": cycle_active,
        "kill_switch": killed,
        "agent_status": "RUNNING"
        if cycle_active
        else "STOPPED"
        if killed
        else "PAUSED"
        if not scheduler_enabled
        else "IDLE",
    }


@app.post("/api/agent/control", responses={400: {"description": "Malformed request body"}, 409: {"description": "Control conflicts with current state"}})
def control_agent(request: AgentControlRequest):
    with db.transaction() as session:
        strategy = session.get(db.StrategyConfig, 1)
        if request.action == "START" and strategy.kill_switch:
            raise HTTPException(409, "Disable the kill switch before starting the agent")
        strategy.config = {
            **strategy.config,
            "scheduler_enabled": request.action == "START",
        }
        if request.action == "STOP":
            strategy.kill_switch = 1
            for order in session.scalars(
                select(db.Order).where(db.Order.status == "PENDING")
            ).all():
                runtime.execution._broker.cancel_order(order.id)
                order.status = "CANCELLED"
        state = agent_state(strategy)
        audit(
            session,
            {
                "START": "AGENT_STARTED",
                "PAUSE": "AGENT_PAUSED",
                "STOP": "AGENT_STOPPED",
            }[request.action],
            {
                "START": "Scheduled paper research enabled",
                "PAUSE": "Future scheduled research paused; active cycle may finish",
                "STOP": "Scheduled research stopped; kill switch enabled and pending orders cancelled",
            }[request.action],
            metadata=state,
        )
    configure(runtime)
    return state


@app.post("/api/cycles/run", responses={409: {"description": "Cycle blocked or already active"}})
def run_cycle():
    try:
        return runtime.run_agent_cycle()
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@app.post("/api/proposals/{proposal_id}/approve", responses={404: {"description": "Proposal not found"}, 409: {"description": "Proposal already resolved or blocked"}, 503: {"description": "Current quote unavailable"}})
def approve(proposal_id: str):
    try:
        return runtime.execution.execute(proposal_id, approved=True)
    except ProviderError as error:
        raise HTTPException(503, "Current quote unavailable; no order was executed") from error
    except ValueError as error:
        msg = str(error)
        if "not found" in msg.lower():
            raise HTTPException(404, msg) from error
        raise HTTPException(409, msg) from error


@app.post("/api/proposals/{proposal_id}/reject", responses={404: {"description": "Proposal not found"}, 409: {"description": "Proposal is not pending"}})
def reject(proposal_id: str):
    with db.transaction() as session:
        row = session.get(db.TradeProposal, proposal_id)
        if row is None:
            raise HTTPException(404, f"Proposal '{proposal_id}' not found")
        if row.status != "PENDING_APPROVAL":
            raise HTTPException(409, "No pending approval found")
        row.status = "REJECTED"
        audit(session, "ORDER_REJECTED", "User rejected proposal", proposal_id=proposal_id)
    return {"status": "REJECTED"}


@app.get("/api/research")
def research():
    with db.Session() as session:
        latest = {}
        for item in rows(session, db.ResearchSnapshot):
            latest.setdefault(item["symbol"], item)
        return list(latest.values())


@app.post("/api/research/{symbol}/analyze", responses={400: {"description": "Symbol is not allowlisted"}, 503: {"description": "Analysis provider unavailable"}})
def analyze(symbol: str):
    normalized = symbol.strip().upper()
    try:
        bundle, _ = runtime.analyze_symbol(normalized, manual=True)
        return bundle
    except ProviderAccessError as error:
        raise HTTPException(503, "Symbol unavailable under current Twelve Data subscription; no order was executed") from error
    except ValueError as error:
        if "allowlist" in str(error):
            raise HTTPException(400, str(error)) from error
        raise HTTPException(503, "Analysis unavailable; no order was executed") from error
    except Exception as error:
        raise HTTPException(503, "Analysis unavailable; no order was executed") from error


@app.get("/api/activity")
def activity():
    with db.Session() as session:
        return rows(session, db.AuditEvent)


@app.get("/api/proposals")
def proposals():
    with db.Session() as session:
        return rows(session, db.TradeProposal)


@app.get("/api/orders")
def orders():
    with db.Session() as session:
        return rows(session, db.Order)


@app.get("/api/dashboard")
def dashboard():
    with db.Session() as session:
        strategy = session.get(db.StrategyConfig, 1)
        portfolio, positions = runtime.execution.ledger.portfolio(session, runtime.market)
        snapshots = [
            s
            for s in reversed(rows(session, db.PortfolioSnapshot, 10000))
            if not s.get("archived_allocation")
        ]
        proposals = rows(session, db.TradeProposal)
        for p in positions:
            latest = next((x for x in proposals if x["symbol"] == p["symbol"]), None)
            p["latest_ai_view"] = latest["action"] if latest else "UNREVIEWED"
        orders = rows(session, db.Order, 10000)
        returns = [
            float(o.get("realized_pnl", 0) or 0)
            for o in orders
            if o.get("status") == "FILLED" and o.get("action") == "SELL"
        ]
        equity = [
            float(s.get("total_portfolio_value") or s.get("portfolio_value") or 0)
            for s in snapshots
        ] + [float(portfolio.get("total_portfolio_value") or 0)]
        benchmark = universe_benchmark(snapshots)
        analytics = {
            **metrics(returns, equity),
            "starting_capital": portfolio["initial_capital"],
            "current_portfolio_value": portfolio["total_portfolio_value"],
            "absolute_pnl": str(
                Decimal(portfolio["total_portfolio_value"]) - Decimal(portfolio["initial_capital"])
            ),
            "realized_pnl": portfolio["realized_pnl"],
            "unrealized_pnl": portfolio["unrealized_pnl"],
            "trade_count": sum(o["status"] == "FILLED" for o in orders),
            "benchmark_return": benchmark["benchmark_return"] if benchmark else None,
            "benchmark": benchmark,
            "performance": agent_performance(session),
        }
        return {
            "portfolio": portfolio,
            "positions": positions,
            "snapshots": snapshots,
            "latest_decision": proposals[0] if proposals else None,
            "mode": strategy.config["mode"],
            **agent_state(strategy),
            "data_mode": settings.data_mode.upper(),
            "last_refreshed": now().isoformat(),
            "settings": strategy.config,
            "supported_symbols": [
                {"symbol": symbol, "name": company.name, "sector": company.sector}
                for symbol, company in SUPPORTED.items()
            ],
            "analytics": analytics,
        }


def agent_replay(prices, dates, data_mode, source):
    """Replay the rule-based agent with the saved strategy settings (exits, costs, sizing)."""
    config = StrategyConfig.model_validate(get_settings())
    result = replay(prices, config, dates)
    return {
        **result,
        "strategy": "agent_rules",
        "benchmark_return": result["buy_and_hold_return"],
        "data_mode": data_mode,
        "mock": data_mode == "mock",
        "source": source,
        "weaknesses": [
            "Replays the rule-based policy, not the AI model",
            "Fills at each session's close; no intraday stops or gaps",
            f"Average exposure {Decimal(result['average_exposure']) * 100:.1f}% of capital; compare returns with that in mind",
            "Charge rates are approximations",
        ],
    }


class BacktestRequest(StrictModel):
    symbol: str = "ITC"
    strategy: str = "sma_20_50"
    start_date: date = date(2025, 1, 1)
    end_date: date = date(2026, 1, 1)
    prices: list[float] | None = Field(default=None, max_length=10000)


@app.post("/api/backtests/run", responses={400: {"description": "Invalid strategy, symbol, date range, or price history"}, 503: {"description": "Historical provider unavailable"}})
def backtest(request: BacktestRequest):
    if request.strategy not in ("sma_20_50", "agent_rules") or request.symbol not in get_settings()["universe"]:
        raise HTTPException(400, "Unsupported strategy or symbol")
    days = (request.end_date - request.start_date).days
    if days < 90 or days > 3650:
        raise HTTPException(400, "Use a historical period between 90 and 3650 days")
    effective_period = None
    dates = None
    data_mode = "user_supplied" if request.prices is not None else settings.data_mode
    source = "USER_SUPPLIED" if request.prices is not None else "MOCK synthetic daily closes"
    if request.prices is not None:
        prices = request.prices
    elif data_mode == "live":
        # Never relabel the latest N observations as a requested historical date range.
        try:
            candles = runtime.market.candles(request.symbol, 5000)
        except ProviderError as error:
            raise HTTPException(503, "Historical provider unavailable; backtest not run") from error
        selected = [
            row for row in candles
            if request.start_date <= datetime.fromisoformat(row["timestamp"]).astimezone(ZoneInfo("Asia/Kolkata")).date() <= request.end_date
        ]
        prices = [row["close"] for row in selected]
        dates = [row["timestamp"] for row in selected]
        source = selected[-1]["source"] if selected else "Provider historical candles"
        if selected:
            effective_period = {"first_candle": selected[0]["timestamp"], "last_candle": selected[-1]["timestamp"], "observations": len(selected)}
    else:
        prices = runtime.market.history(request.symbol, max(60, int(days * 5 / 7)))
    try:
        if request.strategy == "agent_rules":
            result = agent_replay(prices, dates, data_mode, source)
        else:
            result = QuantEngine().backtest(prices, data_mode=data_mode, source=source)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return {
        **result,
        "symbol": request.symbol,
        "period": {
            "start_date": str(request.start_date),
            "end_date": str(request.end_date),
            "warmup_sessions": 51,
            "effective_period": effective_period,
            "date_basis": "provider candle timestamps" if data_mode == "live" else "Undated closes; requested dates specify sample length only",
        },
        "source": source,
    }
