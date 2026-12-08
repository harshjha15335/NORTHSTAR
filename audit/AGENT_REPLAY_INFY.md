# Agent replay on real INFY daily closes

Run on 2026-12-08 with `trading-platform/scripts/replay_sweep.py` and `backend/app/replay.py`, over the 260 Twelve Data INFY daily candles saved by the Phase 3 audit ([`PHASE_3_INFY_CANDLES.json`](PHASE_3_INFY_CANDLES.json), 2025-09-17 to 2026-09-24). The first 50 sessions warm up the moving averages, so trading starts on 2025-11-27. No network, database or broker was used.

The replay is the **rule-based policy**, not the AI model: trend entry (SMA20 > SMA50, close > SMA50, positive 20-session return), trend exit (close < SMA50), the automatic exit rules, the re-entry cooldown, order sizing from the risk limits, and the paper cost model. Orders fill at each session's close.

## Results

Over the trading window INFY fell **35.9%** (buy and hold).

| Configuration (₹1,00,000 capital) | Return | Avg. exposure | Max drawdown | Trades | Charges |
|---|---|---|---|---|---|
| Defaults (10% order cap, 20% position cap, 5% stop, 10% target, 30-day hold, 5-day cooldown) | −0.71% | 2.9% | 1.6% | 3 | ₹110 |
| Defaults without the cooldown | −0.70% | 3.1% | 1.5% | 4 | ₹148 |
| 90% order and position caps | −6.25% | 26.9% | 13.7% | 3 | ₹636 |
| 90% caps, no stop/target/holding rules (trend exit only) | −7.79% | 29.8% | 14.0% | 2 | ₹416 |

With the default **₹5,000** capital the agent made **no trades**: one INFY share (₹1,000–1,650) never fits the ₹500 per-order cap.

A sweep of 144 exit-rule combinations at default sizing (stop off/3/5/8%, target off/10/15/25%, trailing off/5/8%, holding off/30/60 days) gave returns between −0.67% and −1.01%.

## What this shows

- The trend filter kept the agent out of most of the decline. At the default caps, the small exposure (about 3%) explains most of the gap to buy and hold, so the −0.7% versus −35.9% comparison flatters the rules.
- At 90% caps (about 27% average exposure), the full rule set lost 6.2%, against roughly −9.7% for buy and hold scaled to the same exposure, and 7.8% with the trend exit alone. The stop-loss helped a little here.
- The 30-day holding limit sold a winning position and the trend rule bought it back the next session, paying a round trip for nothing. This led to the new re-entry cooldown (`reentry_cooldown_days`, default 5), enforced by the risk engine for every buy and mirrored in the replay. It removed one round trip (₹38 of charges) with the same return.
- Exit-rule settings barely change the outcome on this data. **The defaults were not tuned**: one stock over one falling year cannot tell which stop or target is better, and choosing the best row would fit noise.

## Limits

One symbol, one year, one market regime (a steady decline). Fills at the close, so stops cannot fill intraday and gaps are taken in full. Charge rates are approximations. The AI model is not replayed. Rerun over several symbols and years, with your own candle files, before drawing conclusions:

```
backend/.venv/bin/python scripts/replay_sweep.py ../audit/PHASE_3_INFY_CANDLES.json --capital 100000
```
