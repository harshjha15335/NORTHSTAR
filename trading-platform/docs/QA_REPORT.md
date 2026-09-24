# QA report

## Scope and environment

Windows 11, Python 3.12 virtual environment, Chromium via Playwright, disposable SQLite databases, mock providers, and `PaperBroker`. No brokerage credentials or real orders were used.

## Results

- Backend test suite: 95 passed (including core, agent control, independent safety, properties, data quality, live provider contracts, and xAI manual analysis); 0 failures.
- Production frontend build: passed cleanly (`tsc -b && vite build`, 1589 modules transformed).
- Property/data-quality suite: Hypothesis exercised 450 generated financial cases plus generated metric sequences.
- Axe audit: all six primary terminal views pass with zero serious or critical violations.
- Browser control tests: navigation, settings confirmation/rejection, kill switch/resume, and duplicate cycle interaction covered and passing (6 of 6 Playwright tests passed).
- Existing full journey: paper research, fill accounting, persistence, drawer tabs, chart controls, backtest, stop behavior, and mobile overflow covered.

## Findings

### Critical

No open critical safety defects found in the tested mock/paper configuration.

### High

No open high safety defects found in the tested mock/paper configuration.

### Medium

**QA-001 — Automated accessibility defects**  
Component: chart and settings UI. Initial axe scan found a focusable control nested inside an SVG `img`, unlabeled capital/provider fields, and 18 low-contrast text nodes. The chart now exposes a group containing keyboard-operable points, fields have accessible names, and affected terminal colors meet the automated AA threshold. Status: fixed and verified.

### Low

**QA-002 — Direct repository-root pytest invocation is misleading**  
Environment: Windows. Running `backend\.venv\Scripts\python.exe -m pytest backend/tests -q` from the project root caused two child-process tests to miss the backend module path: 65 passed, 2 failed. The supported `npm test` command runs pytest from `backend/` and produced 67 passed. Recommendation: use documented commands or explicitly set child `PYTHONPATH`. Status: harness behavior documented; application unaffected.

**QA-003 — Test client deprecation warning**  
The suite reports a Starlette warning about the current `httpx` compatibility layer. It does not affect results. Status: open dependency-maintenance item.

## Security and fault evidence

The suite verifies untrusted origins and hosts are rejected, unexpected model fields cannot enter strict schemas, malformed broker fills remain `UNKNOWN`, uncertain orders cannot be retried, provider/risk/database failures cannot reach the broker, the kill switch survives persistence, and concurrent requests create at most one order. Static review found no `eval()` execution path and `.env` is ignored.

## Limits

Automated accessibility cannot replace screen-reader/manual keyboard review. Screenshot baselines detect pixel drift but require intentional review when the reference design changes. Local TestClient latency is suitable for regression comparison, not capacity planning. Live provider reliability and paid xAI behavior require separate credentialed, read-only staging runs.
