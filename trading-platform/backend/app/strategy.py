"""Rule-based trend policy and position sizing shared by the live agent and the replay.

The entry rule is a plain trend filter: the 20-session average is above the
50-session average, the close is above the 50-session average and the last 20
sessions' return is positive. The signal exit is a close below the 50-session
average. Stops, targets and holding limits live in app/exits.py.
"""

from decimal import ROUND_FLOOR, Decimal

from .costs import estimate

MIN_HISTORY = 51


def _sma(values, length):
    return sum(values[-length:]) / length


def trend_signal(sma_20: float, sma_50: float, close: float, momentum_20: float) -> str:
    """ENTER, EXIT or NONE from precomputed indicators."""
    if close < sma_50:
        return "EXIT"
    if sma_20 > sma_50 and momentum_20 > 0:
        return "ENTER"
    return "NONE"


def signal_from_closes(closes) -> str:
    """Signal using closes up to and including the latest session."""
    if len(closes) < MIN_HISTORY:
        return "NONE"
    return trend_signal(_sma(closes, 20), _sma(closes, 50), closes[-1], closes[-1] / closes[-21] - 1)


def buy_quantity(price: Decimal, config, cash: Decimal, held_quantity: int = 0) -> int:
    """Largest whole-share buy that fits the order, position and cash-reserve limits after charges."""
    if price <= 0:
        return 0
    capital = config.strategy_capital
    order_room = capital * config.max_single_order_percentage
    position_room = capital * config.max_position_percentage - price * held_quantity
    cash_room = cash - capital * config.minimum_cash_reserve_percentage
    room = min(order_room, position_room, cash_room)
    quantity = int((room / price).to_integral_value(rounding=ROUND_FLOOR)) if room > 0 else 0
    # Charges and slippage can push a borderline order over the limit; step down until it fits.
    while quantity > 0:
        fill = estimate("BUY", price, quantity, config)
        if fill.value <= order_room and -fill.cash_change("BUY") <= cash_room:
            break
        quantity -= 1
    return quantity
