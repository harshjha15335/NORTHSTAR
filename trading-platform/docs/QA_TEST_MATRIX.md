# QA test matrix

Updated: 2026-09-24. All automated execution uses a disposable SQLite database, mock/read-only data, and `PaperBroker`. Real-money execution is disabled.

| Feature | Test layer | Automated evidence | Status |
|---|---|---|---|
| Strategy cash and decimal accounting | Unit/integration | `test_core.py`, `test_independent_safety.py` | PASS |
| ₹5,000 capital isolation under generated proposals | Property, 150 generated examples | `test_properties.py` | PASS |
| No short selling | Property, 100 generated examples | `test_properties.py` | PASS |
| Kill switch rejects generated orders | Property, 100 generated examples | `test_properties.py` | PASS |
| Return/drawdown bounds | Property, 100 generated sequences | `test_properties.py` | PASS |
| Invalid, missing, non-finite prices | Data quality | `test_data_quality.py` | PASS |
| Backtest determinism | Data quality | `test_data_quality.py` | PASS |
| Duplicate order/cycle across threads and processes | Concurrency | `test_independent_safety.py` | PASS via `npm test` |
| Broker timeout and uncertain outcome | Fault injection/recovery | `test_independent_safety.py` | PASS |
| Provider failure and lock release | Fault injection/recovery | `test_independent_safety.py` | PASS |
| CORS, trusted hosts, schema rejection | Security | `test_independent_safety.py` | PASS |
| Agent start/pause/stop persistence | Integration/E2E | `test_agent_control.py`, `terminal.spec.ts` | PASS |
| Navigation and settings confirmation | E2E controls | `controls.spec.ts` | PASS |
| Rapid duplicate UI action | E2E/concurrency | `controls.spec.ts` | PASS |
| Stock detail drawer and tabs | E2E | `terminal.spec.ts` | PASS |
| Backtest UI | E2E | `terminal.spec.ts` | PASS |
| Desktop/mobile overflow | Responsive E2E | `terminal.spec.ts`, `visual.spec.ts` | PASS |
| WCAG automated rules on all six views | axe | `accessibility.spec.ts` | PASS after fixes |
| Desktop/mobile screenshot regression | Playwright snapshots | `visual.spec.ts` | CONFIGURED |
| API/cycle/backtest latency | Repeatable benchmark | `performance-baseline.py` | PASS / recorded |
| Real provider contracts and source integrity | Unit/fault-injection | `test_live_data_providers.py`, `test_manual_analysis_xai.py` | PASS |
| Manual analysis flow without broker execution | Backend integration | `test_manual_analysis_xai.py`, `POST /api/research/{symbol}/analyze` | PASS |
| Live external network calls (Twelve Data, NewsAPI, xAI) | External credentialed | Blocked at Credential Boundary | AWAITING KEYS |

`npm test` runs 95 backend tests and the production frontend build. `npm run test:ui` runs all 6 Playwright browser, accessibility, control, responsive, and visual tests. `npm run benchmark` verifies system performance baseline.
