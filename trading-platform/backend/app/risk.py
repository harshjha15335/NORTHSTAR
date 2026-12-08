from decimal import Decimal

from .costs import estimate
from .schemas import RiskCheck, RiskEvaluation, now

MAXIMUM_PROPOSAL_AGE_SECONDS = 15 * 60


class RiskEngine:
    """No provider or LLM calls. All amounts use trusted quotes and strategy ledger."""

    def evaluate(self, proposal, observation, context):
        checks = []

        def check(name, condition, reason):
            checks.append(
                RiskCheck(name=name, status="PASS" if condition else "FAIL", reason=reason)
            )

        config = context["config"]
        price = observation.price
        quantity = proposal.proposed_quantity
        value = price * quantity
        capital = config.strategy_capital
        cash = context["cash"]
        held = context["positions"].get(proposal.symbol, 0)
        buy = proposal.action == "BUY"
        # Charges and slippage are estimated with the same model the paper broker uses.
        fill = estimate(proposal.action, price, quantity, config) if price.is_finite() and price > 0 else None
        cash_after = cash + fill.cash_change(proposal.action) if fill else Decimal("-Infinity")
        age = (now() - observation.market_timestamp).total_seconds()
        proposal_age = (
            (now() - proposal.timestamp).total_seconds()
            if proposal.timestamp.tzinfo is not None
            else float("inf")
        )
        check(
            "fresh_proposal",
            0 <= proposal_age <= MAXIMUM_PROPOSAL_AGE_SECONDS,
            "Proposal must be at most 15 minutes old; expired proposals require re-analysis",
        )
        check(
            "mode",
            config.mode in ("PAPER", "APPROVAL"),
            "Only paper and explicit-approval paper modes may reach execution",
        )
        check(
            "live_trading",
            config.broker_provider == "paper" and config.mode != "AUTONOMOUS",
            "Only paper broker is implemented",
        )
        check(
            "kill_switch",
            not context["kill_switch"],
            "Global backend kill switch must be disabled",
        )
        check(
            "allowlist",
            proposal.symbol in config.universe and observation.symbol == proposal.symbol,
            "Symbol must match a configured trusted NSE quote",
        )
        check(
            "instrument",
            observation.instrument == "NSE_CASH",
            "Only NSE cash equities; no leverage, derivatives or short selling",
        )
        check(
            "fresh_market_data",
            0 <= age <= config.maximum_market_data_age,
            f"Market observation age: {age:.2f}s",
        )
        check(
            "price",
            price.is_finite() and price > 0,
            "Trusted price must be finite and positive",
        )
        check(
            "quantity",
            type(quantity) is int and quantity > 0,
            "Positive integer shares required",
        )
        check(
            "action",
            proposal.action in ("BUY", "SELL"),
            "Only BUY or SELL can create an order",
        )
        check(
            "sufficient_cash",
            cash_after >= 0,
            "Cash covers trusted order value plus estimated charges; a sell must cover its own charges",
        )
        check(
            "strategy_capital",
            not buy or context["deployed"] + value <= capital,
            "Cost basis deployed cannot exceed isolated initial allocation",
        )
        check(
            "max_order",
            value <= capital * config.max_single_order_percentage,
            "Recomputed order value must fit per-order limit",
        )
        check(
            "max_position",
            not buy or (held + quantity) * price <= capital * config.max_position_percentage,
            "Post-trade marked position must fit concentration limit",
        )
        check(
            "cash_reserve",
            not buy or cash_after >= capital * config.minimum_cash_reserve_percentage,
            "Retain configured cash reserve",
        )
        last_sell = context.get("last_sell", {}).get(proposal.symbol)
        cooldown = config.reentry_cooldown_days
        check(
            "reentry_cooldown",
            not buy or cooldown is None or last_sell is None
            or (now() - last_sell).total_seconds() >= cooldown * 86400,
            f"No buy within {cooldown} days of selling the same symbol" if cooldown else "Re-entry cooldown disabled",
        )
        check(
            "max_positions",
            not buy or held > 0 or len(context["positions"]) < config.max_open_positions,
            "Maximum number of open positions",
        )
        check(
            "max_daily_trades",
            not buy or context["daily_trades"] < config.max_trades_per_day,
            "Daily filled-order limit (Asia/Kolkata trading date); risk-reducing sells exempt",
        )
        check(
            "daily_loss",
            not buy or context["daily_loss"] < config.max_daily_loss_percentage,
            "Daily equity loss must remain below limit to add risk; sells may still exit",
        )
        check(
            "drawdown",
            not buy or context["drawdown"] < config.max_total_drawdown_percentage,
            "Peak-to-current drawdown must remain below limit to add risk; sells may still exit",
        )
        check("tradeable", observation.tradeable, "Instrument is tradeable")
        check(
            "market_session",
            observation.session_open,
            "Appropriate market session (mock simulation session when MOCK)",
        )
        deviation = (
            abs(proposal.current_price - price) / price if price > 0 else Decimal("Infinity")
        )
        check(
            "price_deviation",
            deviation <= config.max_price_deviation_percentage
            and (not buy or price <= proposal.maximum_entry_price),
            "Latest quote must match proposal tolerance and entry ceiling",
        )
        check(
            "no_duplicate_pending",
            not context["duplicate"],
            "No duplicate pending/uncertain order for symbol",
        )
        check(
            "idempotency",
            not context["already_ordered"],
            "Proposal can create at most one order",
        )
        check("broker_healthy", context["broker_healthy"], "Broker connection healthy")
        check("broker_verified", context["broker_verified"], "Broker state is verifiable")
        check(
            "no_short_selling",
            buy or quantity <= held,
            "Cannot sell more shares than owned",
        )
        check(
            "confidence",
            proposal.confidence >= config.minimum_confidence_threshold,
            "Informational confidence never overrides other controls",
        )
        check(
            "ledger_consistent",
            context["ledger_consistent"],
            "Ledger reconciles cash, cost basis and realized profit",
        )
        return RiskEvaluation(passed=all(c.status == "PASS" for c in checks), checks=checks)
