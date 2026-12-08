from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select

from . import database as db
from .brokers import ApprovedOrder, PaperBroker
from .costs import estimate
from .portfolio import StrategyCapitalLedger
from .risk import RiskEngine
from .schemas import StrategyConfig, TradeProposal, now


def record(session, model, data, key=None, **kwargs):
    row = model(id=key or str(uuid4()), data=data, **kwargs)
    session.add(row)
    return row


def audit(
    session,
    event_type,
    message,
    cycle_id=None,
    proposal_id=None,
    symbol=None,
    metadata=None,
):
    return record(
        session,
        db.AuditEvent,
        {
            "event_type": event_type,
            "message": message,
            "cycle_id": cycle_id,
            "proposal_id": proposal_id,
            "symbol": symbol,
            "metadata": metadata or {},
        },
    )


def rows(session, model, limit=200):
    result = session.scalars(select(model).order_by(model.timestamp.desc()).limit(limit)).all()
    return [
        {
            "id": item.id,
            "timestamp": item.timestamp.replace(tzinfo=UTC).isoformat(),
            **item.data,
            **({"status": item.status} if hasattr(item, "status") else {}),
        }
        for item in result
    ]


class ExecutionService:
    def __init__(self, market):
        self.market = market
        self._authorization = object()
        self._broker = PaperBroker(self._authorization)
        self.risk = RiskEngine()
        self.ledger = StrategyCapitalLedger()

    def context(self, session, executing=False):
        strategy = session.get(db.StrategyConfig, 1)
        config = StrategyConfig.model_validate(strategy.config)
        portfolio, positions = self.ledger.portfolio(session, self.market)
        snapshots = [
            s for s in rows(session, db.PortfolioSnapshot, None) if not s.get("archived_allocation")
        ]
        capital = config.strategy_capital
        total = Decimal(portfolio["total_portfolio_value"])
        peak = max([capital, total] + [Decimal(s["total_portfolio_value"]) for s in snapshots])
        today = now().astimezone(ZoneInfo("Asia/Kolkata")).date()
        snapshot_dates = [
            (
                s,
                datetime.fromisoformat(s["timestamp"]).astimezone(ZoneInfo("Asia/Kolkata")).date(),
            )
            for s in snapshots
        ]
        previous_close = next((s for s, date in snapshot_dates if date < today), None)
        today_snapshots = [s for s, date in reversed(snapshot_dates) if date == today]
        day_start = (
            Decimal(previous_close["total_portfolio_value"])
            if previous_close
            else (
                Decimal(today_snapshots[0]["total_portfolio_value"]) if today_snapshots else capital
            )
        )
        orders = session.scalars(select(db.Order)).all()
        daily_trades = sum(
            o.status == "FILLED"
            and o.timestamp.replace(tzinfo=UTC).astimezone(ZoneInfo("Asia/Kolkata")).date() == today
            for o in orders
        )
        last_sell = {}
        for order in orders:
            if order.status == "FILLED" and order.data.get("action") == "SELL":
                symbol, at = order.data.get("symbol"), order.timestamp.replace(tzinfo=UTC)
                last_sell[symbol] = max(at, last_sell.get(symbol, at))
        account = self._broker.get_account()
        deployed = Decimal(portfolio["capital_deployed"])
        return {
            "config": config,
            "cash": strategy.cash,
            "deployed": deployed,
            "positions": {p["symbol"]: p["quantity"] for p in positions},
            "kill_switch": bool(strategy.kill_switch),
            "daily_trades": daily_trades,
            "daily_loss": max(Decimal(0), (day_start - total) / day_start)
            if day_start > 0
            else Decimal(1),
            "drawdown": (peak - total) / peak,
            "broker_healthy": account["healthy"],
            "broker_verified": account["verified"]
            and not any(o.status in ("UNKNOWN", "SUBMITTED", "PENDING") for o in orders),
            # One paisa absorbs 6-decimal rounding of fee-inclusive average cost.
            "ledger_consistent": abs(strategy.cash + deployed - capital - strategy.realized_pnl)
            < Decimal(".01")
            and strategy.cash >= 0,
            "orders": orders,
            "last_sell": last_sell,
            "executing": executing,
        }

    def evaluate(self, session, proposal, executing=False):
        context = self.context(session, executing)
        context["already_ordered"] = any(
            o.proposal_id == proposal.proposal_id for o in context["orders"]
        )
        context["duplicate"] = any(
            o.data.get("symbol") == proposal.symbol
            and o.status in ("PENDING", "SUBMITTED", "UNKNOWN")
            for o in context["orders"]
        )
        quote_reader = (
            getattr(self.market, "quote_for_execution", self.market.quote)
            if executing else self.market.quote
        )
        quote = quote_reader(proposal.symbol)
        result = self.risk.evaluate(proposal, quote, context)
        record(
            session,
            db.RiskEvaluation,
            {"proposal_id": proposal.proposal_id, **result.model_dump(mode="json")},
        )
        for check in result.checks:
            record(
                session,
                db.RiskCheck,
                {"proposal_id": proposal.proposal_id, **check.model_dump(mode="json")},
            )
        audit(
            session,
            "RISK_CHECK_PASSED" if result.passed else "RISK_CHECK_FAILED",
            "Deterministic risk evaluation completed",
            proposal.cycle_id,
            proposal.proposal_id,
            proposal.symbol,
            result.model_dump(mode="json"),
        )
        return result, quote

    def execute(self, proposal_id, approved=False):
        with db.transaction() as session:
            row = session.get(db.TradeProposal, proposal_id)
            if row is None:
                raise ValueError("Proposal not found")
            if row.status not in ("PROPOSED", "PENDING_APPROVAL"):
                raise ValueError("Proposal is already resolved")
            proposal = TradeProposal.model_validate(
                {k: v for k, v in row.data.items() if k not in ("risk", "exit_rule")}
            )
            config = StrategyConfig.model_validate(session.get(db.StrategyConfig, 1).config)
            if row.status == "PENDING_APPROVAL" and not approved:
                raise ValueError("Explicit user approval required")
            result, quote = self.evaluate(
                session, proposal, executing=approved or config.mode != "APPROVAL"
            )
            row.data = {**row.data, "risk": result.model_dump(mode="json")}
            if not result.passed:
                row.status = "REJECTED"
                audit(
                    session,
                    "ORDER_REJECTED",
                    "Risk checks rejected execution",
                    proposal.cycle_id,
                    proposal_id,
                    proposal.symbol,
                )
                return {"status": row.status, "risk": result.model_dump(mode="json")}
            if config.mode == "APPROVAL" and not approved:
                row.status = "PENDING_APPROVAL"
                return {"status": row.status, "risk": result.model_dump(mode="json")}
            order_id = str(uuid4())
            expected = estimate(proposal.action, quote.price, proposal.proposed_quantity, config)
            data = {
                "proposal_id": proposal_id,
                "symbol": proposal.symbol,
                "action": proposal.action,
                "quantity": proposal.proposed_quantity,
                "price": str(quote.price),
                "value": str(quote.price * proposal.proposed_quantity),
                "estimated_fees": str(expected.fees),
                "idempotency_key": proposal_id,
            }
            order = record(
                session,
                db.Order,
                data,
                key=order_id,
                proposal_id=proposal_id,
                status="PENDING",
            )
            session.flush()  # Durable intent at transaction commit; paper side effects share this transaction.
            audit(
                session,
                "ORDER_CREATED",
                "Paper intent recorded before broker invocation",
                proposal.cycle_id,
                proposal_id,
                proposal.symbol,
            )
            try:
                fill = self._broker.place_order(
                    ApprovedOrder(proposal, quote.price, self._authorization, config)
                )
            except TimeoutError:
                order.status = "UNKNOWN"
                row.status = "UNKNOWN"
                audit(
                    session,
                    "SYSTEM_ERROR",
                    "Broker outcome unknown; duplicate retry blocked",
                    proposal.cycle_id,
                    proposal_id,
                    proposal.symbol,
                )
                return {"status": "UNKNOWN"}
            except Exception:
                order.status = row.status = "REJECTED"
                audit(
                    session,
                    "ORDER_REJECTED",
                    "Paper broker rejected order",
                    proposal.cycle_id,
                    proposal_id,
                    proposal.symbol,
                )
                return {"status": "REJECTED"}
            try:
                valid_fill = (
                    isinstance(fill, dict)
                    and fill.get("status") == "FILLED"
                    and type(fill.get("quantity")) is int
                    and fill["quantity"] == proposal.proposed_quantity
                    and Decimal(fill["price"]).is_finite()
                    and Decimal(fill["price"]) == expected.price
                    and Decimal(fill["fees"]) == expected.fees
                    and Decimal(fill["slippage"]) == expected.slippage
                )
            except (KeyError, TypeError, ValueError, ArithmeticError):
                valid_fill = False
            if not valid_fill:
                order.status = row.status = "UNKNOWN"
                audit(
                    session,
                    "SYSTEM_ERROR",
                    "Unexpected broker response; reconciliation required",
                    proposal.cycle_id,
                    proposal_id,
                    proposal.symbol,
                )
                return {"status": "UNKNOWN"}
            strategy = session.get(db.StrategyConfig, 1)
            position = session.get(db.Position, proposal.symbol)
            quantity, price, fees = fill["quantity"], Decimal(fill["price"]), Decimal(fill["fees"])
            value = price * quantity
            realized = Decimal(0)
            if proposal.action == "BUY":
                # Buy charges are part of the cost basis, so break-even and exits account for them.
                cost = value + fees
                strategy.cash -= cost
                if position:
                    position.average_cost = (position.average_cost * position.quantity + cost) / (
                        position.quantity + quantity
                    )
                    position.quantity += quantity
                else:
                    session.add(
                        db.Position(
                            symbol=proposal.symbol,
                            quantity=quantity,
                            average_cost=cost / quantity,
                            thesis=proposal.thesis,
                            invalidation=proposal.invalidation_conditions,
                            opened_at=now(),
                            peak_price=price,
                        )
                    )
            else:
                realized = (price - position.average_cost) * quantity - fees
                strategy.cash += value - fees
                strategy.realized_pnl += realized
                position.quantity -= quantity
                if position.quantity == 0:
                    session.delete(position)
            order.status = row.status = "FILLED"
            order.data = {**data, "fill": fill, "realized_pnl": str(realized)}
            record(
                session,
                db.Fill,
                {"order_id": order_id, **fill, "realized_pnl": str(realized)},
            )
            audit(
                session,
                "ORDER_SUBMITTED",
                "Authorized order sent to PaperBroker",
                proposal.cycle_id,
                proposal_id,
                proposal.symbol,
            )
            audit(
                session,
                "ORDER_FILLED",
                "Paper execution filled and strategy ledger updated",
                proposal.cycle_id,
                proposal_id,
                proposal.symbol,
            )
            return {
                "status": "FILLED",
                "order_id": order_id,
                "risk": result.model_dump(mode="json"),
            }
