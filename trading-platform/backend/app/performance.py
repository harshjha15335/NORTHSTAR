"""How the autonomous agent is doing: costs paid, closed trades by exit reason, decisions."""

from collections import Counter
from datetime import UTC
from decimal import Decimal

from sqlalchemy import select

from . import database as db


def agent_performance(session):
    proposals = {p.id: p for p in session.scalars(select(db.TradeProposal)).all()}
    filled = sorted(
        (o for o in session.scalars(select(db.Order)).all() if o.status == "FILLED"),
        key=lambda o: o.timestamp,
    )
    total_fees = Decimal(0)
    closed, by_reason = [], {}
    for order in filled:
        fill = order.data.get("fill") or {}
        fees = Decimal(str(fill.get("fees", "0")))
        total_fees += fees
        if order.data.get("action") != "SELL":
            continue
        proposal = proposals.get(order.proposal_id)
        reason = (proposal.data.get("exit_rule") if proposal else None) or "AI_DECISION"
        pnl = Decimal(str(order.data.get("realized_pnl", "0")))
        closed.append({
            "timestamp": order.timestamp.replace(tzinfo=UTC).isoformat(),
            "symbol": order.data.get("symbol"),
            "quantity": order.data.get("quantity"),
            "exit_price": fill.get("price"),
            "fees": str(fees),
            "realized_pnl": str(pnl),
            "reason": reason,
        })
        bucket = by_reason.setdefault(reason, {"count": 0, "wins": 0, "losses": 0, "realized_pnl": Decimal(0)})
        bucket["count"] += 1
        bucket["wins"] += pnl > 0
        bucket["losses"] += pnl < 0
        bucket["realized_pnl"] += pnl
    agent = [p for p in proposals.values() if p.status != "ANALYSIS_ONLY" and not p.data.get("exit_rule")]
    blocked = Counter(
        check["name"]
        for p in proposals.values() if p.status == "REJECTED"
        for check in (p.data.get("risk") or {}).get("checks", []) if check.get("status") != "PASS"
    )
    return {
        "total_fees": str(total_fees),
        "filled_orders": len(filled),
        "closed_trades": list(reversed(closed))[:50],
        "exits_by_reason": {k: {**v, "realized_pnl": str(v["realized_pnl"])} for k, v in sorted(by_reason.items())},
        "decisions": dict(Counter(p.data.get("action") for p in agent)),
        "proposal_outcomes": dict(Counter(p.status for p in proposals.values() if p.status != "ANALYSIS_ONLY")),
        "top_risk_blocks": [{"check": name, "count": count} for name, count in blocked.most_common(5)],
    }


def universe_benchmark(snapshots):
    """Equal-weight buy-and-hold of the configured symbols versus the strategy, over the same window.

    `snapshots` are portfolio snapshot dicts, oldest first. Only snapshots taken at the end of a
    cycle carry benchmark prices; symbols missing from either end are left out.
    """
    marked = [s for s in snapshots if s.get("benchmark_prices") and not s.get("archived_allocation")]
    if len(marked) < 2:
        return None
    first, last = marked[0], marked[-1]
    symbols = sorted(set(first["benchmark_prices"]) & set(last["benchmark_prices"]))
    if not symbols:
        return None
    ratios = [Decimal(last["benchmark_prices"][s]) / Decimal(first["benchmark_prices"][s]) for s in symbols]
    benchmark = sum(ratios, Decimal(0)) / len(ratios) - 1
    strategy = Decimal(last["total_portfolio_value"]) / Decimal(first["total_portfolio_value"]) - 1
    return {
        "name": "Equal-weight buy-and-hold of the configured symbols",
        "symbols": symbols,
        "since": first["timestamp"],
        "until": last["timestamp"],
        "benchmark_return": str(benchmark),
        "strategy_return": str(strategy),
        "excess_return": str(strategy - benchmark),
        "note": "Benchmark is before trading charges; the strategy is after them.",
    }
