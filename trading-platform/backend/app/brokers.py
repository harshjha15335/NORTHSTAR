from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal

from . import database as db
from .costs import estimate
from .schemas import TradeProposal


@dataclass(frozen=True)
class ApprovedOrder:
    proposal: TradeProposal
    price: Decimal
    authorization: object
    config: object = None  # StrategyConfig; supplies the cost model for simulated fills


class Broker(ABC):
    @abstractmethod
    def get_account(self): ...
    @abstractmethod
    def place_order(self, order: ApprovedOrder): ...
    @abstractmethod
    def cancel_order(self, order_id: str): ...
    @abstractmethod
    def get_cash(self): ...
    @abstractmethod
    def get_positions(self): ...
    @abstractmethod
    def get_orders(self): ...
    @abstractmethod
    def get_order_status(self, order_id): ...


class FillSimulator:
    def fill(self, order):
        quantity = order.proposal.proposed_quantity
        cost = estimate(order.proposal.action, order.price, quantity, order.config)
        return {
            "price": str(cost.price),
            "reference_price": str(order.price),
            "quantity": quantity,
            "fees": str(cost.fees),
            "fee_breakdown": cost.breakdown,
            "slippage": str(cost.slippage),
            "status": "FILLED",
        }


class PaperBroker(Broker):
    def __init__(self, authorization):
        self._authorization = authorization
        self.simulator = FillSimulator()

    def get_account(self):
        return {
            "healthy": True,
            "verified": True,
            "broker": "paper",
            "real_money": False,
        }

    def place_order(self, order):
        if not isinstance(order, ApprovedOrder) or order.authorization is not self._authorization:
            raise PermissionError("Only ExecutionService may authorize paper fills")
        return self.simulator.fill(order)

    def cancel_order(self, order_id):
        return {"order_id": order_id, "status": "CANCELLED"}

    def get_cash(self):
        with db.Session() as session:
            return session.get(db.StrategyConfig, 1).cash

    def get_positions(self):
        from sqlalchemy import select

        with db.Session() as session:
            return [
                {
                    "symbol": p.symbol,
                    "quantity": p.quantity,
                    "average_cost": str(p.average_cost),
                }
                for p in session.scalars(select(db.Position))
            ]

    def get_orders(self):
        from sqlalchemy import select

        with db.Session() as session:
            return [
                {"id": p.id, "status": p.status, **p.data}
                for p in session.scalars(select(db.Order))
            ]

    def get_order_status(self, order_id):
        with db.Session() as session:
            order = session.get(db.Order, order_id)
            return order.status if order else None


class ZerodhaBroker(Broker):
    def get_account(self):
        raise RuntimeError("Live broker adapter is deliberately unavailable")

    def place_order(self, order):
        raise RuntimeError("Live execution is disabled")

    def cancel_order(self, order_id):
        raise RuntimeError("Live execution is disabled")

    def get_cash(self):
        raise RuntimeError("Live execution is disabled")

    def get_positions(self):
        raise RuntimeError("Live execution is disabled")

    def get_orders(self):
        raise RuntimeError("Live execution is disabled")

    def get_order_status(self, order_id):
        raise RuntimeError("Live execution is disabled")


class UpstoxBroker(ZerodhaBroker):
    pass
