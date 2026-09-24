# Independent safety review

Reviewed scope: local development paper trading. Real-money execution remains unavailable.

## Verified boundaries

The combined suite passes 64 tests. `tests/test_independent_safety.py` includes service-level and separate-process probes; `tests/test_core.py` checks deterministic risk and schema boundaries.

- Decimal buy/sell accounting and weighted average cost reconcile cash, holdings and realized profit, including fractional rupee prices and partial position sales.
- Forged order values and confidence=1 do not override quote-based order limits. Allowlist, instrument, quantity, cash, allocation, concentration, position count, reserve, daily trades, loss, drawdown, freshness, session, duplicate and broker checks remain backend decisions.
- Two independent OS processes submitting one proposal produce one order and one fill. Two processes starting the same cycle produce one cycle.
- UNKNOWN broker outcomes remain persisted and block new orders across all symbols. Retrying the original proposal cannot create another order.
- Unexpected fill shapes, boolean quantities and unsupported nonzero costs become UNKNOWN and do not mutate the ledger.
- Changed quote/cash and kill-switch state are rechecked on approval. Live execution is still blocked because there is no live adapter.
- Model attempts to change the assigned symbol fail before order creation. Malformed fields, invalid quantities and invalid JSON are rejected.
- News, market-data and AI failures cause no trade. Database and risk-engine exceptions cannot reach broker submission.
- Daily risk includes the prior trading-day mark, so overnight losses are not erased by the first intraday snapshot.
- Changing capital before the first order archives the old allocation's marks and starts a new baseline; the funding change is not reported as investment return. Old snapshots remain persisted.
- Untrusted Origin mutations and invalid Host requests are rejected. Settings changes require an explicit confirmation field; live AUTONOMOUS mode cannot be enabled.

The browser integration test additionally verifies persisted initial capital, a paper fill, research layers and sources, backtest results, server-side stop persistence after reload, retention of holdings, and mobile layout without page overflow.

## Findings fixed

1. Unknown outcomes initially blocked only the same symbol. Execution now blocks on any unresolved broker order.
2. The first intraday mark initially masked overnight losses. Prior-day close is now the daily baseline.
3. The emergency stop control initially shared the cycle's busy state. Stop remains available while research is running and does not require a confirmation dialog.
4. Percentage/currency units differed between backend analytics and frontend formatting. Display units now match their metrics.
5. Unexpected fill responses could raise before preserving uncertainty. They now retain UNKNOWN intent and leave cash/positions unchanged.
6. Changing allocation could appear as performance or drawdown. Separate allocation baselines fix this without deleting records.
7. Mobile grid minimum widths caused horizontal page overflow. Panels now shrink while wide tables scroll internally.

## Limits of this review

- These tests establish the implemented paper path's behavior; they are not a proof against arbitrary future code modifications.
- Paper broker invocation and ledger mutation share a database transaction. An external broker requires committed intent before network submission, reconciliation and recovery tests; the paper transaction must not be reused unchanged for live trading.
- Database and service restarts after an unclean active cycle remain fail-closed and require inspected recovery.
- PostgreSQL, live brokerage, real exchange calendars, real data provenance and paid xAI requests have not been exercised.
- Docker Compose configuration validates, but the Docker Desktop engine was unavailable for container startup.
- One upstream Starlette warning reports deprecation of its httpx TestClient integration. Tests still pass; no validation failures were hidden.
