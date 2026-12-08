"""Deterministic exit rules for open positions.

These rules never call a model. A triggered rule produces a full-quantity SELL
proposal that still passes through the RiskEngine and ExecutionService.
"""

from decimal import Decimal

from .schemas import StrategyConfig, TradeProposal


def exit_trigger(position, price: Decimal, config: StrategyConfig, at) -> tuple[str, str] | None:
    """Return (rule, reason) for the first rule the position breaches, else None."""
    cost = Decimal(position.average_cost)
    peak = max(Decimal(position.peak_price), price) if position.peak_price is not None else None
    if config.stop_loss_percentage is not None:
        floor = cost * (1 - config.stop_loss_percentage)
        if price <= floor:
            return "STOP_LOSS", f"Price {price} is at or below stop {floor:.2f}"
    if config.trailing_stop_percentage is not None and peak is not None and peak > cost:
        floor = peak * (1 - config.trailing_stop_percentage)
        if price <= floor:
            return "TRAILING_STOP", f"Price {price} fell to or below trailing stop {floor:.2f} (peak {peak})"
    if config.take_profit_percentage is not None:
        target = cost * (1 + config.take_profit_percentage)
        if price >= target:
            return "TAKE_PROFIT", f"Price {price} reached target {target:.2f}"
    if config.max_holding_days is not None and position.opened_at is not None:
        opened = position.opened_at
        if opened.tzinfo is None:
            from datetime import UTC

            opened = opened.replace(tzinfo=UTC)
        held_days = (at - opened).total_seconds() / 86400
        if held_days >= config.max_holding_days:
            return "MAX_HOLDING_PERIOD", f"Held {held_days:.1f} days; limit {config.max_holding_days}"
    return None


def exit_proposal(position, quote, cycle_id: str, rule: str, reason: str, at) -> TradeProposal:
    price = quote.price
    quantity = position.quantity
    text = f"Automatic {rule.replace('_', ' ').lower()} exit: {reason}."
    return TradeProposal(
        cycle_id=cycle_id,
        timestamp=at,
        symbol=position.symbol,
        action="SELL",
        # A rule-based exit is not a model judgement; confidence only satisfies the schema gate.
        confidence=Decimal(1),
        current_price=price,
        proposed_quantity=quantity,
        estimated_order_value=price * quantity,
        maximum_entry_price=price,
        thesis=text,
        why_now=reason,
        fundamental_view="Not used: deterministic exit rule",
        technical_view="Not used: deterministic exit rule",
        news_view="Not used: deterministic exit rule",
        quant_view="Not used: deterministic exit rule",
        portfolio_context=f"Closing {quantity} shares bought at average {position.average_cost}",
        bull_case="Not applicable",
        base_case="Not applicable",
        bear_case="Not applicable",
        supporting_factors=[f"Configured {rule} rule"],
        major_risks=["Price may recover after exit"],
        entry_conditions=["Every deterministic risk check passes"],
        invalidation_conditions=[],
        expected_holding_period="Exit now",
        source_ids=[f"market-{position.symbol}"],
    )
