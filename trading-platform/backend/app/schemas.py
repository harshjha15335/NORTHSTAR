from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from .universe import DEFAULT_UNIVERSE, SUPPORTED


def now() -> datetime:
    return datetime.now(UTC)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class StrategyConfig(StrictModel):
    mode: Literal["PAPER", "APPROVAL", "AUTONOMOUS"] = "PAPER"
    strategy_capital: Decimal = Field(default=Decimal(5000), gt=0, le=100000000)
    universe: list[str] = Field(
        default_factory=lambda: list(DEFAULT_UNIVERSE)
    )
    max_position_percentage: Decimal = Field(default=Decimal(".20"), gt=0, le=1)
    max_single_order_percentage: Decimal = Field(default=Decimal(".10"), gt=0, le=1)
    minimum_cash_reserve_percentage: Decimal = Field(default=Decimal(".10"), ge=0, le=1)
    max_open_positions: int = Field(default=5, ge=1, le=100)
    max_trades_per_day: int = Field(default=3, ge=1, le=100)
    max_daily_loss_percentage: Decimal = Field(default=Decimal(".02"), gt=0, le=1)
    max_total_drawdown_percentage: Decimal = Field(default=Decimal(".10"), gt=0, le=1)
    minimum_confidence_threshold: Decimal = Field(default=Decimal(".65"), ge=0, le=1)
    maximum_market_data_age: int = Field(default=120, ge=1, le=604800)
    max_price_deviation_percentage: Decimal = Field(default=Decimal(".02"), gt=0, le=Decimal(".1"))
    # Automatic exits, enforced deterministically every cycle. None disables a rule.
    stop_loss_percentage: Decimal | None = Field(default=Decimal(".05"), gt=0, le=Decimal(".5"))
    take_profit_percentage: Decimal | None = Field(default=Decimal(".10"), gt=0, le=5)
    trailing_stop_percentage: Decimal | None = Field(default=None, gt=0, le=Decimal(".5"))
    max_holding_days: int | None = Field(default=30, ge=1, le=3650)
    # Days after any sell of a symbol before it may be bought again; prevents sell-then-rebuy churn.
    reentry_cooldown_days: int | None = Field(default=5, ge=1, le=365)
    # Paper-fill realism: statutory delivery charges (app/costs.py), brokerage and slippage.
    simulate_costs: bool = True
    brokerage_per_order: Decimal = Field(default=Decimal(0), ge=0, le=1000)
    slippage_bps: int = Field(default=5, ge=0, le=500)
    # With live data, scheduled cycles run only during NSE cash-market hours.
    trading_hours_only: bool = True
    scheduler_enabled: bool = False
    scheduler_interval_minutes: int = Field(default=15, ge=1, le=1440)
    llm_provider: Literal["mock", "rules", "xai"] = "mock"
    market_data_provider: Literal["mock", "live"] = "mock"
    broker_provider: Literal["paper"] = "paper"

    @field_validator("universe")
    @classmethod
    def valid_universe(cls, value):
        if not value or len(set(value)) != len(value) or not set(value) <= SUPPORTED.keys():
            raise ValueError("Choose unique symbols from the supported NSE cash equity universe")
        return value


class TradeProposal(StrictModel):
    proposal_id: str = Field(default_factory=lambda: str(uuid4()))
    cycle_id: str
    timestamp: datetime = Field(default_factory=now)
    symbol: str
    action: Literal["BUY", "SELL", "HOLD", "NO_ACTION"]
    confidence: Decimal = Field(ge=0, le=1)
    current_price: Decimal = Field(gt=0)
    proposed_quantity: int = Field(ge=0, strict=True)
    estimated_order_value: Decimal = Field(ge=0)
    maximum_entry_price: Decimal = Field(gt=0)
    thesis: str
    why_now: str
    fundamental_view: str
    technical_view: str
    news_view: str
    quant_view: str
    portfolio_context: str
    bull_case: str
    base_case: str
    bear_case: str
    supporting_factors: list[str]
    major_risks: list[str]
    entry_conditions: list[str]
    invalidation_conditions: list[str]
    expected_holding_period: str
    source_ids: list[str]


class Observation(StrictModel):
    symbol: str
    price: Decimal
    source: str = "MOCK synthetic data"
    market_timestamp: datetime = Field(default_factory=now)
    retrieved_at: datetime = Field(default_factory=now)
    instrument: str = "NSE_CASH"
    tradeable: bool = True
    session_open: bool = True
    mock: bool = True
    provider: str = "mock"
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    volume: int | None = Field(default=None, ge=0)
    delayed: bool = False
    delay_seconds: int | None = Field(default=None, ge=0)


class RiskCheck(StrictModel):
    name: str
    status: Literal["PASS", "FAIL", "ERROR"]
    reason: str


class RiskEvaluation(StrictModel):
    passed: bool
    checks: list[RiskCheck]


class KillSwitchRequest(StrictModel):
    enabled: StrictBool


class AgentControlRequest(StrictModel):
    action: Literal["START", "PAUSE", "STOP"]


class SettingsUpdate(StrategyConfig):
    confirm: bool = False
