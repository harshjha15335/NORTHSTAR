from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Integer, Numeric, String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings
from .schemas import StrategyConfig as ConfigSchema
from .schemas import now


class Base(DeclarativeBase):
    pass


class StrategyConfig(Base):
    __tablename__ = "strategy_config"
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    config: Mapped[dict] = mapped_column(JSON)
    cash: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=Decimal(5000))
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(20, 6), default=0)
    kill_switch: Mapped[int] = mapped_column(default=0)
    cycle_active: Mapped[int] = mapped_column(default=0)


class Position(Base):
    __tablename__ = "positions"
    symbol: Mapped[str] = mapped_column(String, primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)
    average_cost: Mapped[Decimal] = mapped_column(Numeric(20, 6))
    thesis: Mapped[str] = mapped_column(String)
    invalidation: Mapped[list] = mapped_column(JSON)
    # Exit tracking; NULL for positions opened before migration 0002.
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    peak_price: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)


class RecordMixin:
    id: Mapped[str] = mapped_column(String, primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(JSON)


class TradeProposal(RecordMixin, Base):
    __tablename__ = "trade_proposals"
    status: Mapped[str] = mapped_column(String, default="PROPOSED")


class Order(RecordMixin, Base):
    __tablename__ = "orders"
    proposal_id: Mapped[str] = mapped_column(String, unique=True)
    status: Mapped[str] = mapped_column(String)


# Typed tables retain independently queryable research and audit histories.
for _name, _table in [
    ("PortfolioSnapshot", "portfolio_snapshots"),
    ("FundamentalAnalysis", "fundamental_analyses"),
    ("TechnicalAnalysis", "technical_analyses"),
    ("NewsAnalysis", "news_analyses"),
    ("QuantAnalysis", "quant_analyses"),
    ("PortfolioRiskAnalysis", "portfolio_risk_analyses"),
    ("RiskEvaluation", "risk_evaluations"),
    ("RiskCheck", "risk_checks"),
    ("Fill", "fills"),
    ("ResearchSnapshot", "research_snapshots"),
    ("AgentCycle", "agent_cycles"),
    ("AuditEvent", "audit_events"),
]:
    globals()[_name] = type(_name, (RecordMixin, Base), {"__tablename__": _table})


def make_engine(url):
    engine = create_engine(
        url,
        connect_args={"check_same_thread": False, "timeout": 15}
        if url.startswith("sqlite")
        else {},
    )
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def sqlite_settings(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")

    return engine


engine = make_engine(settings.database_url)
Session = sessionmaker(engine, expire_on_commit=False)


def initialize():
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
    with Session.begin() as session:
        if not session.get(StrategyConfig, 1):
            config = ConfigSchema(
                llm_provider="xai"
                if settings.llm_provider == "xai" and settings.xai_api_key
                else "mock"
            )
            session.add(
                StrategyConfig(
                    id=1,
                    config=config.model_dump(mode="json"),
                    cash=config.strategy_capital,
                )
            )
        else:
            # A process cannot legitimately retain an in-memory cycle across a
            # backend restart. Release only the persisted execution lock and
            # preserve a durable failure record for post-mortem inspection.
            strategy = session.get(StrategyConfig, 1)
            if strategy.cycle_active:
                strategy.cycle_active = 0
                cycle_model = globals()["AgentCycle"]
                audit_model = globals()["AuditEvent"]
                running = session.query(cycle_model).all()
                for cycle in running:
                    if cycle.data.get("status") == "RUNNING":
                        cycle.data = {
                            **cycle.data,
                            "status": "FAILED",
                            "error": "Backend restarted during active cycle",
                        }
                session.add(
                    audit_model(
                        id=str(uuid4()),
                        data={
                            "event_type": "SYSTEM_ERROR",
                            "message": "Recovered stale cycle lock after backend restart",
                            "cycle_id": None,
                            "proposal_id": None,
                            "symbol": None,
                            "metadata": {"recovered_cycles": sum(
                                cycle.data.get("error")
                                == "Backend restarted during active cycle"
                                for cycle in running
                            )},
                        },
                    )
                )


@contextmanager
def transaction():
    with Session() as session:
        try:
            if engine.dialect.name == "sqlite":
                session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            else:
                session.query(StrategyConfig).filter_by(id=1).with_for_update().first()
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise
