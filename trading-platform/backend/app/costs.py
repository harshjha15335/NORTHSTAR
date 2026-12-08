"""Paper-fill transaction costs for NSE cash-equity delivery trades.

The statutory rates below are approximations of the published Indian delivery
charges at the time of writing. They change from time to time and differ slightly
by broker, so check them against your broker's current charge sheet before
relying on paper results. Every amount is Decimal and rounded to paise.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

PAISE = Decimal("0.01")

STT_RATE = Decimal("0.001")  # Securities transaction tax, delivery, buy and sell
EXCHANGE_RATE = Decimal("0.0000297")  # NSE transaction charge
SEBI_RATE = Decimal("0.000001")  # SEBI turnover fee, ₹10 per crore
STAMP_RATE_BUY = Decimal("0.00015")  # Stamp duty, buy side only
GST_RATE = Decimal("0.18")  # On brokerage, exchange, SEBI and DP charges
DP_CHARGE_SELL = Decimal("13.50")  # Depository charge per scrip per sell, before GST


def _paise(value: Decimal) -> Decimal:
    return value.quantize(PAISE, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class FillCost:
    price: Decimal  # executed price per share after slippage
    value: Decimal  # price * quantity
    fees: Decimal  # all charges in rupees
    slippage: Decimal  # per-share price difference from the reference quote
    breakdown: dict

    def cash_change(self, action: str) -> Decimal:
        """Signed change to strategy cash: buys pay value plus fees, sells receive value less fees."""
        return -(self.value + self.fees) if action == "BUY" else self.value - self.fees


def estimate(action: str, reference_price: Decimal, quantity: int, config) -> FillCost:
    """Deterministic fill price and charges for a paper order."""
    if not config.simulate_costs:
        value = reference_price * quantity
        return FillCost(reference_price, value, Decimal(0), Decimal(0), {})
    buy = action == "BUY"
    offset = reference_price * Decimal(config.slippage_bps) / Decimal(10000)
    price = _paise(reference_price + offset if buy else reference_price - offset)
    value = price * quantity
    brokerage = _paise(Decimal(config.brokerage_per_order)) if quantity else Decimal(0)
    stt = _paise(value * STT_RATE)
    exchange = _paise(value * EXCHANGE_RATE)
    sebi = _paise(value * SEBI_RATE)
    stamp = _paise(value * STAMP_RATE_BUY) if buy else Decimal(0)
    dp = DP_CHARGE_SELL if not buy and quantity else Decimal(0)
    gst = _paise((brokerage + exchange + sebi + dp) * GST_RATE)
    breakdown = {
        "brokerage": brokerage, "stt": stt, "exchange": exchange, "sebi": sebi,
        "stamp_duty": stamp, "dp_charge": dp, "gst": gst,
    }
    fees = sum(breakdown.values(), Decimal(0))
    return FillCost(price, value, fees, abs(price - reference_price),
                    {key: str(_paise(amount)) for key, amount in breakdown.items()})
