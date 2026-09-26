from datetime import UTC
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select

from . import database as db
from .market_data import COMPANIES
from .schemas import now


class StrategyCapitalLedger:
    def portfolio(self, session, market):
        strategy = session.get(db.StrategyConfig, 1)
        positions = []
        deployed = Decimal(0)
        market_value = Decimal(0)
        for item in session.scalars(select(db.Position)).all():
            quote = market.quote(item.symbol)
            cost = item.average_cost * item.quantity
            value = quote.price * item.quantity
            deployed += cost
            market_value += value
            positions.append(
                {
                    "symbol": item.symbol,
                    "company": COMPANIES[item.symbol][0],
                    "quantity": item.quantity,
                    "average_entry": str(item.average_cost),
                    "current_price": str(quote.price),
                    "market_value": str(value),
                    "unrealized_pnl": str(value - cost),
                    "percentage_pnl": str((value / cost - 1) * 100 if cost else Decimal(0)),
                    "latest_ai_view": "HOLD",
                    "thesis": item.thesis,
                    "invalidation_conditions": item.invalidation,
                }
            )
        capital = Decimal(strategy.config["strategy_capital"])
        total = strategy.cash + market_value
        today = now().astimezone(ZoneInfo("Asia/Kolkata")).date()
        snapshots = session.scalars(
            select(db.PortfolioSnapshot).order_by(db.PortfolioSnapshot.timestamp)
        ).all()
        snapshots = [
            snapshot for snapshot in snapshots if not snapshot.data.get("archived_allocation")
        ]
        previous = [
            s
            for s in snapshots
            if s.timestamp.replace(tzinfo=UTC).astimezone(ZoneInfo("Asia/Kolkata")).date() < today
        ]
        day_start = (
            Decimal(previous[-1].data["total_portfolio_value"])
            if previous
            else Decimal(snapshots[0].data["total_portfolio_value"])
            if snapshots
            else capital
        )
        for item in positions:
            item["portfolio_weight"] = (
                str(Decimal(item["market_value"]) / total * 100) if total else "0"
            )
        result = {
            "initial_capital": str(capital),
            "available_cash": str(strategy.cash),
            "capital_deployed": str(deployed),
            "market_value": str(market_value),
            "realized_pnl": str(strategy.realized_pnl),
            "unrealized_pnl": str(market_value - deployed),
            "total_portfolio_value": str(total),
            "today_pnl": str(total - day_start),
            "total_return": str((total / capital - 1) * 100 if capital else Decimal(0)),
        }
        return result, positions
