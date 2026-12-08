"""Replay the rule-based agent over saved daily candles and sweep exit-rule settings.

Usage (from trading-platform):
    backend/.venv/bin/python scripts/replay_sweep.py ../audit/PHASE_3_INFY_CANDLES.json --capital 100000

The candle file is a JSON list of objects with "timestamp" and "close", as saved by
the Phase 3 audit. No network access, no database, no orders.
"""

import argparse
import itertools
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.replay import replay  # noqa: E402
from app.schemas import StrategyConfig  # noqa: E402

STOPS = [None, Decimal(".03"), Decimal(".05"), Decimal(".08")]
TARGETS = [None, Decimal(".10"), Decimal(".15"), Decimal(".25")]
TRAILS = [None, Decimal(".05"), Decimal(".08")]
HOLDS = [None, 30, 60]


def pct(value):
    return "off" if value is None else f"{Decimal(value) * 100:g}%"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candles")
    parser.add_argument("--capital", type=Decimal, default=Decimal(100000))
    parser.add_argument("--top", type=int, default=10)
    args = parser.parse_args()
    candles = json.loads(Path(args.candles).read_text(encoding="utf-8"))
    closes = [row["close"] for row in candles]
    dates = [row["timestamp"] for row in candles]
    base = StrategyConfig(strategy_capital=args.capital)
    default = replay(closes, base, dates)
    results = []
    for stop, target, trail, hold in itertools.product(STOPS, TARGETS, TRAILS, HOLDS):
        config = base.model_copy(update={
            "stop_loss_percentage": stop, "take_profit_percentage": target,
            "trailing_stop_percentage": trail, "max_holding_days": hold,
        })
        results.append(((stop, target, trail, hold), replay(closes, config, dates)))
    results.sort(key=lambda item: Decimal(item[1]["total_return"]), reverse=True)

    print(f"{len(closes)} sessions {dates[0][:10]} to {dates[-1][:10]}, capital {args.capital}")
    print(f"buy and hold: {Decimal(default['buy_and_hold_return']) * 100:.2f}%")
    print(f"current defaults: return {Decimal(default['total_return']) * 100:.2f}%, "
          f"trades {default['trades']}, fees {default['fees_paid']}, "
          f"exposure {Decimal(default['average_exposure']) * 100:.1f}%, exits {default['exits_by_reason']}")
    print(f"\n{'stop':>5} {'target':>6} {'trail':>5} {'hold':>4} | {'return':>7} {'maxDD':>6} {'trades':>6} {'fees':>8} {'exposure':>8}")
    for index, ((stop, target, trail, hold), r) in enumerate(results[: args.top] + results[-3:]):
        if index == args.top:
            print("  ... worst three:")
        print(f"{pct(stop):>5} {pct(target):>6} {pct(trail):>5} {hold or 'off':>4} | "
              f"{Decimal(r['total_return']) * 100:6.2f}% {Decimal(r['max_drawdown']) * 100:5.2f}% "
              f"{r['trades']:>6} {r['fees_paid']:>8} {Decimal(r['average_exposure']) * 100:7.1f}%")


if __name__ == "__main__":
    main()
