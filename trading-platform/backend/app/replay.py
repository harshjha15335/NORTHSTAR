"""Day-by-day replay of the autonomous rule-based agent over daily closes.

Each session mirrors one agent cycle: first the deterministic exit rules from
app/exits.py, then, if nothing was sold that session, the trend entry and signal
exit from app/strategy.py. Orders fill at that session's close through the same
cost model (app/costs.py) and are sized by the same limits as the live agent.

This replays the rules and costs, not the AI model: asking a model about past
dates would leak what it already knows about them.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from .costs import estimate
from .exits import exit_trigger
from .strategy import MIN_HISTORY, buy_quantity, signal_from_closes


def replay(closes, config, dates=None):
    """Replay over closes (oldest first). `dates` (same length) drive the holding-period rule;
    without them each session counts as 7/5 calendar days."""
    if len(closes) <= MIN_HISTORY:
        raise ValueError(f"At least {MIN_HISTORY + 1} daily closes required")
    if dates is not None and len(dates) != len(closes):
        raise ValueError("dates must match closes")
    floats = [float(c) for c in closes]
    if any(not (value > 0) for value in floats):
        raise ValueError("Closes must be positive")
    capital = config.strategy_capital
    cash, position, last_exit = capital, None, None
    fees_paid, trades, equity, exposure = Decimal(0), [], [], []
    start = datetime(2000, 1, 3, tzinfo=UTC)

    def moment(i):
        if dates is None:
            return start + timedelta(days=i * 7 / 5)
        day = dates[i] if isinstance(dates[i], date) else date.fromisoformat(str(dates[i])[:10])
        return datetime(day.year, day.month, day.day, tzinfo=UTC)

    def sell(price, at_index, reason):
        nonlocal cash, position, fees_paid, last_exit
        last_exit = moment(at_index)
        fill = estimate("SELL", price, position.quantity, config)
        cash += fill.cash_change("SELL")
        fees_paid += fill.fees
        pnl = (fill.price - position.average_cost) * position.quantity - fill.fees
        trades.append({
            "entry_session": position.entry_index, "exit_session": at_index,
            "quantity": position.quantity, "entry_cost": str(position.average_cost.quantize(Decimal("0.0001"))),
            "exit_price": str(fill.price), "realized_pnl": str(pnl.quantize(Decimal("0.01"))), "reason": reason,
        })
        position = None

    def cooling(at):
        cooldown = config.reentry_cooldown_days
        return cooldown is not None and last_exit is not None and (at - last_exit).total_seconds() < cooldown * 86400

    first_tradable = MIN_HISTORY - 1
    for i in range(first_tradable, len(floats)):
        price = Decimal(str(closes[i]))
        at = moment(i)
        sold_today = False
        if position is not None:
            position.peak_price = max(position.peak_price, price)
            trigger = exit_trigger(position, price, config, at)
            if trigger:
                sell(price, i, trigger[0])
                sold_today = True
        if not sold_today:
            signal = signal_from_closes(floats[: i + 1])
            if position is not None and signal == "EXIT":
                sell(price, i, "SIGNAL_EXIT")
            elif position is None and signal == "ENTER" and not cooling(at):
                quantity = buy_quantity(price, config, cash)
                if quantity:
                    fill = estimate("BUY", price, quantity, config)
                    cash += fill.cash_change("BUY")
                    fees_paid += fill.fees
                    position = SimpleNamespace(
                        symbol="REPLAY", quantity=quantity,
                        average_cost=-fill.cash_change("BUY") / quantity,
                        peak_price=fill.price, opened_at=at, entry_index=i,
                    )
        held_value = price * position.quantity if position else Decimal(0)
        equity.append(cash + held_value)
        exposure.append(held_value / equity[-1])
    if position is not None:
        sell(Decimal(str(closes[-1])), len(closes) - 1, "END_OF_DATA")
        equity[-1] = cash

    pnls = [Decimal(t["realized_pnl"]) for t in trades]
    peak, drawdown = equity[0], Decimal(0)
    for value in equity:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)
    by_reason = {}
    for trade, pnl in zip(trades, pnls):
        bucket = by_reason.setdefault(trade["reason"], {"count": 0, "realized_pnl": Decimal(0)})
        bucket["count"] += 1
        bucket["realized_pnl"] += pnl
    gains = sum((p for p in pnls if p > 0), Decimal(0))
    losses = -sum((p for p in pnls if p < 0), Decimal(0))
    six = Decimal("0.000001")
    paise = Decimal("0.01")
    average_exposure = sum(exposure, Decimal(0)) / len(exposure)
    return {
        "sessions": len(floats) - first_tradable,
        "final_value": str(equity[-1]),
        "total_return": str((equity[-1] / capital - 1).quantize(six)),
        "buy_and_hold_return": str((Decimal(str(closes[-1])) / Decimal(str(closes[first_tradable])) - 1).quantize(six)),
        # Share of equity held in the stock, averaged over sessions; compare returns with this in mind.
        "average_exposure": str(average_exposure.quantize(six)),
        "max_drawdown": str(drawdown.quantize(six)),
        "trades": len(trades),
        "winning_trades": sum(p > 0 for p in pnls),
        "win_rate": str((Decimal(sum(p > 0 for p in pnls)) / len(pnls)).quantize(six)) if pnls else None,
        "profit_factor": str((gains / losses).quantize(six)) if losses else None,
        "fees_paid": str(fees_paid),
        "exits_by_reason": {k: {**v, "realized_pnl": str(v["realized_pnl"].quantize(paise))} for k, v in sorted(by_reason.items())},
        "trade_log": trades,
        "equity_curve": [float(v / capital) for v in equity],
    }
