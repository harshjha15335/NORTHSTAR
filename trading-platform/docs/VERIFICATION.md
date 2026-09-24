# Verification record — 24 September 2026

## Video-reference UI update

The video-based terminal update passes **67 backend tests** and the expanded browser integration test. The latter exercises START/PAUSE scheduling, RUN NOW, the stock-detail drawer and sources, chart range buttons, existing research/backtest/order views, persistent emergency stop and mobile overflow. Desktop/mobile renders were inspected against extracted reference frames; see UI-REFERENCE.md and ui-terminal-desktop.png / ui-terminal-mobile.png.

The trading-platform production build and backend Ruff checks pass. An incidental build invoked from the parent ASTFLOW directory failed on that separate project's missing frontend dependencies; it is outside this application and was not changed to address those errors.

The original implementation verification follows.

Verified on Windows with Python 3.12.4 and Node.js 24.16.0.

| Check | Observed result |
| --- | --- |
| Backend `python -m pytest -q` | **64 passed**, one upstream Starlette/httpx TestClient deprecation warning |
| `ruff check app tests` | Passed |
| `ruff format --check app tests` | 18 files already formatted |
| `python -m compileall -q app` | Passed |
| Frontend `npm run build` | TypeScript and Vite production build passed |
| Root `npm run test:ui` | **1 integration test passed**, using real API and disposable SQLite database |
| Alembic startup | Fresh databases migrated successfully in API, service and browser tests |
| `docker compose config --quiet` | Passed |
| Docker container runtime | Not tested: Docker Desktop engine unavailable |
| Native `npm run dev` | Both API and Vite started successfully |

The browser test verifies initial ₹5,000/PAPER/MOCK state, agent cycle, one authorized ITC paper fill, cash plus cost-basis reconciliation, persisted research and sources, Python backtest output, displayed orders, persistent kill switch after reload, retained holdings and a 390-pixel mobile layout without horizontal page overflow. No browser JavaScript errors were observed. Desktop and mobile screenshots were visually inspected. A mobile overflow found on the first run was corrected and the test rerun successfully.

Backend tests include schema rejection, individual risk controls, Decimal accounting, concurrent proposals and cycles in separate processes, unknown broker outcomes, approval drift, provider failures, database/risk failures, malformed fills, local HTTP boundaries and allocation baseline changes. See SAFETY-REVIEW.md for details.

The final demo was started with a fresh database after preserving the implementation smoke database as `backend/initial-smoke.db`. It starts with no holdings, ₹5,000 cash, scheduler disabled, kill switch disabled and PAPER mode. The test suite never resets this demo ledger.

Not verified: paid xAI requests, real market/news feeds, live brokers, PostgreSQL deployment and Docker execution. Real-money execution remains unavailable. Mock histories, assumptions and execution limitations are visible in the application and documented in OPERATIONS.md.
