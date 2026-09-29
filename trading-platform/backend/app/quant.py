import math
from statistics import mean, stdev


def moving_average(values, period):
    return mean(values[-period:]) if len(values) >= period else None


def technical(history):
    if len(history) < 200 or any(not math.isfinite(value) or value <= 0 for value in history):
        raise ValueError("At least 200 valid positive daily closes required for technical analysis")
    returns = [b / a - 1 for a, b in zip(history, history[1:])]
    weekly = history[4::5]
    return {
        "daily_trend": "UPTREND" if history[-1] > moving_average(history, 50) else "DOWNTREND",
        "weekly_trend": "UPTREND" if weekly[-1] > moving_average(weekly, 20) else "DOWNTREND",
        "moving_averages": {
            "sma_20": moving_average(history, 20),
            "sma_50": moving_average(history, 50),
            "sma_200": moving_average(history, 200),
        },
        "momentum": {"return_20_sessions": history[-1] / history[-21] - 1},
        "support_levels": [min(history[-20:])],
        "resistance_levels": [max(history[-20:])],
        "volatility_analysis": {"annualized_volatility": stdev(returns) * math.sqrt(252)},
        "volume_analysis": "Volume data unavailable; no volume confirmation",
        "bullish_scenario": {
            "conditions": ["Close above 20-session resistance"],
            "invalidation": ["Close below 50-session average"],
        },
        "neutral_scenario": {
            "conditions": ["Remain inside recent range"],
            "invalidation": ["Break recent range"],
        },
        "bearish_scenario": {
            "conditions": ["Close below support"],
            "invalidation": ["Recover 50-session average"],
        },
    }


def metrics(trade_returns, equity):
    gains = [v for v in trade_returns if v > 0]
    losses = [v for v in trade_returns if v < 0]
    peak = equity[0]
    drawdown = 0
    for value in equity:
        peak = max(peak, value)
        drawdown = max(drawdown, (peak - value) / peak)
    return {
        "number_of_trades": len(trade_returns),
        "trades": len(trade_returns),
        "winning_trades": len(gains),
        "losing_trades": len(losses),
        "win_rate": len(gains) / len(trade_returns) if trade_returns else 0,
        "average_gain": mean(gains) if gains else 0,
        "average_loss": mean(losses) if losses else 0,
        "profit_factor": sum(gains) / abs(sum(losses)) if losses else None,
        "max_drawdown": drawdown,
        "maximum_drawdown": drawdown,
        "total_return": equity[-1] / equity[0] - 1,
    }


class QuantEngine:
    def backtest(self, prices, *, data_mode="mock", source=None):
        if len(prices) < 60 or any(not math.isfinite(p) or p <= 0 for p in prices):
            raise ValueError("At least 60 valid positive daily closes required")
        cash, units, entry = 1.0, 0.0, 0.0
        trades, equity = [], [cash]
        # Signal uses only closes before execution; the next close simulates execution.
        for index in range(51, len(prices)):
            past = prices[:index]
            bullish = moving_average(past, 20) > moving_average(past, 50)
            price = prices[index]
            if bullish and not units:
                entry = price * 1.001
                units, cash = cash / entry, 0
            elif not bullish and units:
                exit_price = price * 0.999
                cash, units = units * exit_price, 0
                trades.append(exit_price / entry - 1)
            equity.append(cash + units * price)
        if units:
            trades.append(prices[-1] * 0.999 / entry - 1)
            equity[-1] = units * prices[-1] * 0.999
        return {
            **metrics(trades, equity),
            "strategy": "sma_20_50",
            "benchmark_return": prices[-1] / prices[51] - 1,
            "regime_performance": {},
            "interpretation": (
                "Calculated from synthetic daily closes; not investment evidence."
                if data_mode == "mock" else
                "Historical simulation on provider closes; not a prediction or probability of profit."
                if data_mode == "live" else
                "Calculated from user-supplied closes; provenance is not independently verified."
            ),
            "weaknesses": [
                "Synthetic history" if data_mode == "mock" else
                "Provider history; corporate-action adjustments not verified" if data_mode == "live" else
                "User-supplied data provenance unverified",
                "Single asset",
                "Regime sample insufficient",
                "0.1% cost each side; no liquidity model",
                "Historical performance does not predict future results",
            ],
            "potential_tests": ["Validate on unseen real historical data"],
            "equity_curve": equity,
            "mock": data_mode == "mock",
            "data_mode": data_mode.upper(),
            "source": source or ("MOCK synthetic daily closes" if data_mode == "mock" else "USER_SUPPLIED"),
        }
