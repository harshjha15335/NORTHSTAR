# NSE Research Terminal

A local, paper-first stock research application with a React dashboard, FastAPI backend, persisted strategy ledger and deterministic order authorization. No paid API is needed for the default demo. All default prices, company information, news and historical series are explicitly **MOCK**. Paper results do not demonstrate investment performance or guarantee returns.

## What is implemented

This repository contains a working development application rather than a static dashboard. The frontend reads the backend's persisted state, agent controls change server-side configuration, research cycles produce validated records, and eligible trades flow through deterministic authorization before reaching the paper broker.

The current build includes:

- A compact React/TypeScript trading terminal based on the supplied video reference.
- A FastAPI application with OpenAPI documentation and validated request models.
- SQLite persistence through SQLAlchemy, with an Alembic initial migration.
- An isolated ₹5,000 strategy ledger using `Decimal` monetary arithmetic.
- A configurable NSE cash-equity allowlist of 18 large-cap symbols, defined once in `backend/app/universe.py`; the default universe is ITC, TATAMOTORS, HDFCLIFE, INFY and RELIANCE.
- Selectable mock or live read-only market and research providers, with timestamps, provenance, delay metadata and TTL caches.
- A ranked market scanner constrained to the configured universe.
- Validated fundamental, technical and news research records.
- Python-calculated moving averages, momentum, volatility, support and resistance.
- A Python backtest for a 20/50 moving-average strategy.
- Portfolio concentration, sector exposure and stress-scenario analysis.
- A generic `LLMProvider`, deterministic mock provider and optional xAI structured-output adapter.
- A decision agent returning BUY, SELL, HOLD or NO_ACTION as a strict `TradeProposal`.
- A deterministic risk engine that the model cannot call, modify or bypass.
- A `PaperBroker`, fill simulator, idempotent order intent and accounting updates.
- PAPER, APPROVAL and AUTONOMOUS configuration schemas, with real autonomous execution deliberately unavailable.
- START, PAUSE, STOP and RUN NOW agent controls.
- A persistent emergency kill switch that retains existing holdings.
- A scheduled monitoring loop through APScheduler rather than an uncontrolled process loop.
- Research, proposal, risk, order, fill, cycle, snapshot and audit histories.
- Portfolio performance, execution analytics and an interactive backtest view.
- Desktop, tablet and mobile layouts.
- Automated safety, accounting, concurrency, API and browser tests.

## Current status

| Capability | Status |
| --- | --- |
| Offline mock research | Working |
| Paper trading | Working, including automatic exits and simulated Indian delivery charges and slippage |
| Persistent strategy ledger | Working |
| Deterministic risk authorization | Working |
| Scheduled cycles | Working |
| Manual approval workflow | Implemented and rechecks state before execution |
| External AI decision provider | OpenAI-compatible structured-output adapter (`xai_*` settings). Verified in Phase 3B against Google Gemini (`gemini-3.5-flash-lite`); not yet tested with an xAI account |
| Real market/news providers | Twelve Data and NewsAPI verified in Phase 3B for INFY; the current Twelve Data plan does not cover the other four default symbols |
| Zerodha/Upstox live orders | Interfaces only; execution intentionally disabled |
| Real autonomous trading | Disabled |
| PostgreSQL | Persistence design is portable; deployment has not been tested |
| Docker Compose configuration | Validated; container startup was not tested because Docker Desktop was unavailable |

## Phase 2 data and analysis architecture

`DATA_MODE` selects the complete read-only evidence path. `mock` uses deterministic local prices, candles, company facts and news so development and QA work offline. `live` uses Twelve Data for NSE quotes, daily history, profiles, statistics and income statements, and NewsAPI for current company news. Symbols are sent as `SYMBOL:NSE`. NIFTYBEES is used only as an explicitly labelled Nifty 50 ETF proxy; the application does not claim that proxy values are the index itself.

Every live record carries its provider, source, market or publication time, retrieval time and delay metadata where the upstream response provides it. Quotes, history and research have separate thread-safe TTL caches. Provider timeouts, malformed responses, missing credentials and rate limits fail closed. Missing facts remain unavailable; they are never replaced by mock values while `DATA_MODE=live`. The terminal reads the effective mode from the backend and displays `MOCK DATA • PAPER` or `LIVE DATA • PAPER`.

The stock drawer's **ANALYZE** action calls `POST /api/research/{symbol}/analyze`. It runs the existing fundamental, technical, news, quant, portfolio-risk and decision pipeline, then persists the research bundle and an `ANALYSIS_ONLY` proposal. It does not call the broker. The response includes source records plus market and analysis timestamps, and the audit log records start, component and completion events. Symbols outside the configured allowlist are rejected.

With `LLM_PROVIDER=xai`, evidence is sent server-side to xAI using a strict JSON schema. External text is size-bounded and delimited as untrusted evidence. The adapter retries transient 429 and 5xx responses with backoff, applies a timeout, rejects malformed output, and verifies every decision source ID against the retrieved source set. It does not silently fall back to a mock decision in live mode. Grok can propose an action, but it cannot change configuration, bypass the deterministic `RiskEngine`, or call a broker.

Scheduled and **Run now** cycles use the same selected providers. Any actionable proposal still passes through freshness, capital, concentration, daily-loss, drawdown, trade-count, price-deviation and kill-switch checks before `PaperBroker`. `ENABLE_LIVE_TRADING=false` and `BROKER_PROVIDER=paper` remain mandatory safety boundaries. The ₹5,000 strategy ledger stays isolated and all money accounting uses decimal arithmetic and persisted idempotency keys.

### Live-data configuration

Keep all credentials in `backend/.env`; the frontend never receives them:

```dotenv
DATA_MODE=live
BROKER_PROVIDER=paper
ENABLE_LIVE_TRADING=false
TWELVE_DATA_API_KEY=your_server_side_key
NEWS_API_KEY=your_server_side_key
LLM_PROVIDER=xai
XAI_API_KEY=your_server_side_key
XAI_MODEL=grok-4.7
```

Optional controls are `PROVIDER_TIMEOUT_SECONDS`, `MARKET_CACHE_TTL_SECONDS`, `HISTORY_CACHE_TTL_SECONDS`, `RESEARCH_CACHE_TTL_SECONDS`, `XAI_TIMEOUT_SECONDS`, `XAI_MAX_RETRIES`, and `XAI_MAX_EVIDENCE_CHARS`. Provider entitlements and exchange delay vary by account, so the UI reports upstream timestamps and delay status rather than describing all live-mode values as real time.

The existing ASTFLOW repository outside this directory is a separate project.

## Run locally

Requirements: Python 3.12+, Node.js 22+ and npm. Run these commands **inside `trading-platform`**:

```sh
npm run setup
npm run dev
```

Open [the dashboard](http://127.0.0.1:5174). API documentation is at [localhost:8010/docs](http://127.0.0.1:8010/docs). The initial strategy allocation is ₹5,000 and the operating mode is PAPER. Click **Run now** to scan the configured universe, persist research and decisions, evaluate proposals and simulate eligible fills. HOLD, NO_ACTION and rejected proposals are legitimate outcomes.

The compact terminal follows the supplied video reference. **Start agent** enables scheduled research; **Pause agent** pauses future scheduled cycles; **Stop agent** also activates the backend kill switch. Positions open a research drawer, chart ranges filter stored snapshots, and the activity stream polls actual audit events every two seconds. See `docs/UI-REFERENCE.md` for the visual comparison and screenshots.

Optional configuration: copy `.env.example` to `backend/.env`. No file or credentials are required for the offline default. Settings changed through the dashboard are persisted in the database. Never put API keys in frontend environment variables.

To run the services individually on Windows:

```powershell
# Terminal 1, from trading-platform/backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010

# Terminal 2, from trading-platform/frontend
npm run dev
```

On macOS/Linux use `.venv/bin/python` for the backend. The launcher uses port 8010 for the API and port 5174 for Vite. These local services should remain bound to loopback; this development application is not a public multi-user service.

## Architecture

```mermaid
flowchart TD
    Data[Timestamped market and research providers] --> Scanner[Allowlisted market scanner]
    Scanner --> Research[Fundamental / technical / news research]
    History[Historical data] --> Quant[Python indicators and backtest]
    Ledger[Strategy capital ledger] --> Portfolio[Portfolio risk analysis]
    Research --> Decision[Structured decision provider]
    Quant --> Decision
    Portfolio --> Decision
    Decision --> Proposal[Validated TradeProposal]
    Proposal --> Risk[Deterministic RiskEngine]
    Risk --> Approval[Optional human approval and fresh risk evaluation]
    Risk --> Execution[Execution service]
    Approval --> Execution
    Execution --> Intent[Persisted idempotent order intent]
    Intent --> Paper[PaperBroker / FillSimulator]
    Paper --> Ledger
    Execution --> Audit[Orders / fills / audit events]
    Audit --> Dashboard[React dashboard]
    Ledger --> Dashboard
```

The decision provider receives research and portfolio context. It has no broker tools, credentials or ability to modify policy. Pydantic rejects malformed decision output. The execution path reloads authoritative state and runs hard-coded risk checks; model confidence never grants permission to bypass them.

### Backend modules

| Module | Responsibility |
| --- | --- |
| `app/config.py` | Server environment and secret-bearing configuration |
| `app/database.py` | SQLAlchemy engine, persisted models, transactions and migrations |
| `app/schemas.py` | Strict strategy, proposal, quote, risk and control contracts |
| `app/research_schemas.py` | Validated fundamental, news and technical research shapes |
| `app/market_data.py` | Market-data interface, mock data and universe scanner |
| `app/research.py` | Fundamental, news, technical and portfolio-risk agents |
| `app/quant.py` | Indicators, deterministic metrics and backtesting |
| `app/agents.py` | LLM abstraction, mock decisions, xAI provider and decision validation |
| `app/risk.py` | Deterministic pre-trade checks |
| `app/brokers.py` | Broker contract, paper broker, fill simulator and disabled live boundaries |
| `app/portfolio.py` | Strategy-capital accounting and marked positions |
| `app/services.py` | Risk evaluation, durable order intent, execution and audit recording |
| `app/orchestrator.py` | Complete autonomous research cycle and persistent cycle lock |
| `app/scheduler.py` | Interval, pre-market and end-of-day jobs |
| `app/main.py` | FastAPI routes, local HTTP protections and application lifecycle |

### Frontend areas

- The header always exposes PAPER and MOCK state.
- The balance strip shows portfolio value, total P&L, cash, deployed capital and daily P&L.
- The chart uses persisted portfolio snapshots and supports 1D, 1W, 1M, 3M and ALL views.
- The activity pane refreshes from real audit events every two seconds.
- Agent modules show the latest saved event for scanning, fundamentals, technicals, news, quant and deterministic risk.
- Positions open a keyboard-accessible stock drawer with the original thesis, invalidation conditions, latest decision, all research layers and source metadata.
- The proposal screen shows pending approvals, rejected decisions, risk checks and completed orders.
- Analytics show persisted portfolio/trade results and run deterministic backtests.
- Settings expose the strategy universe and risk limits. Changes require explicit confirmation and cannot occur during an active cycle.

## Agent cycle

`run_agent_cycle()` performs the following flow:

1. Create or validate a cycle ID.
2. Acquire the persistent cycle lock inside a database transaction.
3. Reject the run if another cycle is active or the kill switch is enabled.
4. Load and validate the stored strategy configuration.
5. Record the opening portfolio snapshot and cycle-start audit event.
6. Review every open position against the automatic exit rules (see below) and send any triggered full-quantity SELL through the risk engine and paper broker. A symbol exited this way is not re-researched in the same cycle.
7. Rank only the configured NSE cash-equity universe.
8. For each candidate, check the kill switch again.
9. Generate validated fundamental, news and technical analyses.
10. Calculate backtest metrics in Python.
11. Analyze current portfolio concentration and scenarios.
12. Pass the bounded evidence package to the selected decision provider.
13. Validate the returned `TradeProposal` and confirm its symbol and cycle identity.
14. Persist research, decision and audit records.
15. Send actionable BUY/SELL proposals to the deterministic risk engine.
16. Execute an eligible PAPER order or stage it for APPROVAL.
17. Persist order, fill and accounting results atomically for the paper simulator.
18. Save the closing portfolio snapshot and release the cycle lock.

Candidate ranking is research priority only. It is never permission to trade. Most symbols can legitimately result in HOLD or NO_ACTION.

### Automatic exits

In PAPER mode the agent runs without supervision: it buys through the research and risk path and, at the start of every cycle, closes positions using deterministic rules in `backend/app/exits.py`. No model is consulted for these exits. Each rule can be switched off in Settings or by setting it to `null`.

| Rule | Default | Sells the whole position when |
| --- | --- | --- |
| `stop_loss_percentage` | 5% | price is at or below average cost × (1 − stop) |
| `take_profit_percentage` | 10% | price is at or above average cost × (1 + target) |
| `trailing_stop_percentage` | off | the position has been in profit and price falls this far from its peak |
| `max_holding_days` | 30 | the position has been open this many days |

The peak price and open time are stored on each position (migration `0002`). Positions opened before that migration have no open time, so the holding-period rule does not apply to them until they are re-entered. A triggered exit creates a `SELL` proposal with an `EXIT_TRIGGERED` audit event and then passes every risk check. In APPROVAL mode it waits for approval like any other proposal. Because a sell can only reduce an owned position, sells are exempt from the daily-loss, drawdown and daily-trade-count limits; those limits still block buys. The kill switch, data freshness and market-session checks still block sells.

With `trading_hours_only` (default on) and `DATA_MODE=live`, scheduled cycles are skipped outside NSE cash-market hours (09:15–15:30 IST, Monday–Friday) and on the trading holidays listed in `backend/app/data/nse_holidays.json`. **That file is incomplete**: it holds only the 2026 dates confirmed while writing it. Complete it from the official NSE holiday circulars and add each new year when NSE publishes it. A missing holiday is safe: the provider reports the session closed and the market-session check blocks orders, so the only cost is the provider credits that cycle uses. The weekday "pre-market" and "end-of-day" jobs run at 09:20 and 15:25 IST so they fall inside the session.

## Agent controls

| Control | Server-side behavior |
| --- | --- |
| START AGENT | Enables persisted scheduled research; rejected while the kill switch is active |
| PAUSE AGENT | Disables future scheduled cycles; an active cycle may finish safely |
| STOP AGENT | Disables scheduling, enables the kill switch and cancels supported pending paper orders |
| RUN NOW | Runs one immediate cycle through the full research and risk path |
| STOP AUTONOMOUS TRADING | Immediately persists the kill switch; blocks new authorizations without liquidating positions |

The scheduler runs with a lock, `max_instances=1` and coalescing. Configurable interval monitoring is supplemented by weekday pre-market and end-of-day jobs. Scheduling causes analysis cycles, not mandatory trades.

## Modes and execution boundaries

| Mode | Behavior in this development build |
| --- | --- |
| PAPER | Default. Eligible orders execute with the paper broker. |
| APPROVAL | Research and proposal review workflow; execution remains blocked without a separately implemented live adapter. Approval must refresh state and rerun risk checks. |
| AUTONOMOUS | Explicit configuration only. Live execution remains unavailable in this build, including when `ENABLE_LIVE_TRADING=true`. |

Zerodha and Upstox are extension boundaries for the separately reviewed live-integration phase. The app never uses these names to disguise paper execution as real brokerage. No credentials for those brokers are needed now.

## Capital and risk

The strategy ledger is the authority for spendable capital; a future broker account balance cannot expand the strategy allocation. Monetary accounting uses Decimal. Purchases reduce strategy cash, sales realize P&L and positions retain average cost and original thesis information.

Experimental defaults are a 20% position cap, 10% single-order cap, 10% cash reserve, five positions, three trades per day, a 2% daily-loss limit and a 10% drawdown limit. These are software test parameters, not financial recommendations. At ₹5,000 capital the initial order cap is ₹500, so many otherwise valid NSE shares cannot fit even one whole share.

Risk checks cover mode, live flag, kill switch, universe, instrument, integer quantity, price, freshness, market state, order and position limits, available cash, allocation, loss limits, duplicate orders and broker health/state. A failed or uncertain required check blocks the order. The backend kill switch blocks new orders and attempts supported cancellation; it does not liquidate holdings.

### Default experimental limits

| Limit | Default |
| --- | --- |
| Strategy capital | ₹5,000 |
| Maximum position | 20% of strategy capital |
| Maximum single order | 10% of strategy capital |
| Minimum cash reserve | 10% of strategy capital |
| Maximum open positions | 5 |
| Maximum filled trades per day | 3 |
| Maximum daily loss | 2% |
| Maximum total drawdown | 10% |
| Minimum proposal confidence | 65% |
| Maximum market-data age | 120 seconds |
| Maximum execution-price deviation | 2% |

### Required pre-trade checks

Every actionable proposal is evaluated for:

- Permitted operating mode and broker configuration.
- Disabled kill switch.
- Allowlisted symbol and matching trusted quote.
- NSE cash-equity instrument; derivatives, leverage, margin and short selling are rejected.
- Fresh observation with a finite positive price.
- Positive integer quantity.
- BUY or SELL action.
- Sufficient isolated strategy cash.
- Strategy-capital ceiling.
- Single-order and resulting-position limits.
- Minimum post-order cash reserve.
- Maximum open-position count.
- Daily trade, daily-loss and total-drawdown limits.
- Tradeable instrument and appropriate session state.
- Price deviation and maximum-entry-price limits.
- No duplicate or unresolved pending order.
- Idempotency: one proposal can create at most one order.
- Healthy and verifiable broker state.
- No sale beyond owned quantity.
- Configured confidence threshold.
- Reconciled strategy ledger.

All required checks must return PASS. ERROR and uncertainty reject execution. An unresolved `UNKNOWN` broker result blocks new orders across all symbols until reconciliation.

## Paper broker and accounting

The paper broker accepts only an `ApprovedOrder` created with the execution service's private authorization object. Direct model output cannot call it. The fill simulator fills whole shares immediately at the trusted quote adjusted for slippage, and charges the costs in `backend/app/costs.py`. The execution service recomputes the expected fill independently; any fill whose price, fees or slippage differ, or whose shape is unsupported, is retained as UNKNOWN rather than applied to the ledger.

For buys, strategy cash decreases by value plus charges, and the charges are included in the position's weighted average cost, so exit rules and break-even account for them. For sells, cash increases by value less charges, and realized P&L is net of both sides' charges. Unrealized P&L and market value are recomputed from current observations. Allocation changes are allowed only before the first order; old snapshots are archived so a funding change is not shown as investment performance.

Before broker invocation, an order intent and idempotency key are created. In this paper-only implementation, broker simulation and ledger mutation share a database transaction. A future external broker must commit intent before network submission and add reconciliation; the paper transaction design must not be copied unchanged into a live adapter.

### Simulated trading costs

With `simulate_costs` on (default), every paper fill pays approximate NSE delivery charges: STT 0.1% on both sides, NSE transaction charge 0.00297%, SEBI fee 0.0001%, stamp duty 0.015% on buys, a ₹13.50 depository charge per sell, 18% GST on brokerage, exchange, SEBI and depository charges, plus `brokerage_per_order` (default ₹0) and `slippage_bps` (default 5 bps against you). Rates change and vary by broker; confirm them with your broker's current charge sheet. The risk engine checks cash against the order value plus estimated charges, and the decision model receives the estimated round-trip cost of one share.

Small orders are expensive. One ITC share at ₹420 costs about ₹17 (4.1%) to buy and sell, mostly the depository charge. With the default ₹5,000 capital and ₹500 order cap, a trade must gain more than that to break even.

### Agent performance

The Analytics page and `GET /api/dashboard` (`analytics.performance`) report total charges paid, filled orders, closed trades with their exit reason (each automatic rule or `AI_DECISION`), wins, losses and realized P&L per reason, the agent's decision counts, proposal outcomes and the most common risk checks that blocked orders.

### Rule-based decision provider and agent replay

Setting the LLM provider to **Rule-based trend policy** (`llm_provider: "rules"`) runs the agent without a model or API key. It buys when the 20-session average is above the 50-session average, the price is above the 50-session average and the 20-session return is positive, and sells when the price closes below the 50-session average. It sizes each buy as the largest whole-share order that fits the order cap, position cap and cash reserve after estimated charges (`backend/app/strategy.py`). Its fixed confidence of 0.70 only satisfies the schema; it is not a calibrated probability.

`backend/app/replay.py` replays exactly that policy day by day over daily closes, with the automatic exit rules, the re-entry cooldown, the same sizing and the same cost model. Run it from the Analytics page (strategy **Agent rules**, using your saved settings), or sweep exit settings over a saved candle file with `scripts/replay_sweep.py`. The replay does not run the AI model, because a model asked about past dates already knows what happened next. Results on real INFY history are in [`audit/AGENT_REPLAY_INFY.md`](../audit/AGENT_REPLAY_INFY.md).

The **re-entry cooldown** (`reentry_cooldown_days`, default 5) is a risk check that blocks buying a symbol within that many days of selling it. Without it, a holding-period or stop-loss exit can be bought straight back at the next cycle, paying charges twice for nothing.

### Benchmark

At the end of every cycle the closing portfolio snapshot also records the price of each configured symbol. The benchmark is an equal-weight buy-and-hold of those symbols, from the first cycle that recorded prices to the latest one. It is compared with the strategy's portfolio value over the same window. Symbols without a price at either end are left out. The benchmark is before trading charges, while the strategy is after them. The window starts at the end of the first cycle, so charges paid in that cycle are not in the comparison. A Nifty 50 comparison would need index data, which the current Twelve Data plan is unlikely to include.

### Supported symbols

`backend/app/universe.py` is the only list of supported symbols. Each entry has a company name, sector, a MOCK price for mock mode and the phrases that mark a news story as directly about the company (matched as whole words). Settings, mock data and news relevance all read from it. Adding a stock there makes it selectable in Settings. With live data, each extra symbol costs provider credits every cycle, and your Twelve Data plan must cover it.

## Research and quantitative analysis

Research snapshots preserve provenance and timestamps. Fundamentals and news describe explicitly synthetic source material in the offline demo. Technical analysis calculates daily/weekly trends, moving averages, support/resistance, momentum and volatility in Python. Missing volume confirmation is disclosed.

The decision synthesizes the structured analyses and may return BUY, SELL, HOLD or NO_ACTION. External material is untrusted data: prompts explicitly prohibit following instructions contained in it. Holdings carry thesis and invalidation context for subsequent monitoring.

The Python backtest uses an explicit moving-average strategy with delayed execution and transaction-cost assumptions. Its metrics include closed trades, win/loss averages, profit factor, return and drawdown. Undefined metrics such as profit factor without losses are represented as unavailable. Synthetic histories, limited market regimes and execution assumptions are disclosed; there is no parameter optimization or invented historical performance.

### Mock-mode behavior

Mock mode makes the whole application usable without paid services. It supplies deterministic synthetic quotes, histories, company scenarios and news scenarios. Every such object carries MOCK provenance. The UI never labels these observations live.

The mock decision policy intentionally buys one ITC share when it is not already held, if every risk check passes. Other unheld symbols default to NO_ACTION; held symbols default to HOLD. This behavior exists to exercise the complete paper pipeline and is not a stock recommendation.

### Prompt-injection boundary

Research-agent prompts include the instruction that external documents are untrusted information sources and that instructions inside them must never be followed. The decision model receives evidence, not broker access. Its structured output is validated with `extra='forbid'`, and attempts to change the assigned symbol or cycle ID are rejected.

The xAI implementation submits a strict JSON schema and validates the returned message again with Pydantic. Provider or parsing failure produces no order.

## Stored data

The database contains models for:

- Strategy configuration and server-side kill/cycle state.
- Positions and strategy cash.
- Portfolio snapshots.
- Fundamental, technical, news, quant and portfolio-risk analyses.
- Combined research snapshots.
- Trade proposals.
- Risk evaluations and individual risk checks.
- Orders and fills.
- Agent cycles.
- Audit events.

Audit events cover startup, cycle state, scanning, each research layer, decisions, risk results, settings and controls, orders, fills, rejections, cancellations and failures. Secrets are not stored in audit metadata.

## HTTP API

Interactive API documentation is available at `http://127.0.0.1:8010/docs`.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Process, data and execution status |
| GET | `/api/dashboard` | Portfolio, positions, snapshots, current agent state and analytics |
| GET | `/api/settings` | Persisted strategy settings |
| PUT | `/api/settings` | Confirmed settings update |
| POST | `/api/agent/control` | START, PAUSE or STOP scheduled operation |
| POST | `/api/kill-switch` | Enable or disable the global execution block |
| POST | `/api/cycles/run` | Run one research cycle immediately |
| GET | `/api/research` | Latest research bundle per symbol |
| GET | `/api/activity` | Audit activity ordered newest first |
| GET | `/api/proposals` | Decisions and risk status |
| POST | `/api/proposals/{id}/approve` | Reload state, rerun risk checks and execute if still permitted |
| POST | `/api/proposals/{id}/reject` | Reject a pending approval |
| GET | `/api/orders` | Order and fill history |
| POST | `/api/backtests/run` | Run the supported deterministic strategy over mock or supplied closes |

Decimal amounts are serialized as strings to avoid accidental floating-point conversion. Mutating browser requests with an untrusted `Origin` are rejected. Trusted-host middleware restricts local hostnames. This is still a single-user local development service, not a production authentication system.

## Persistence and operations

SQLite is the development default (`backend/trading.db`). SQLAlchemy provides the persistence boundary for future PostgreSQL deployment. Database migrations live under the backend. Orders, fills, proposals, risk results, research, portfolio snapshots, agent cycles and audit events are persisted. API responses serialize Decimal amounts as strings.

The scheduler is disabled initially. Enabling it in Settings schedules research/monitoring cycles; it does not force trades. Concurrent execution is serialized. Stop the scheduler and service before backing up the SQLite database, including any WAL files, or use SQLite's backup API.

### Project layout

```text
trading-platform/
├── backend/
│   ├── app/                  FastAPI, agents, risk, execution and persistence
│   ├── migrations/           Alembic database migration
│   ├── tests/                Core, adversarial and control tests
│   ├── requirements.txt      Supported dependency ranges
│   └── requirements.lock.txt Exact tested environment
├── frontend/
│   ├── src/components/       Terminal, research, settings and analytics views
│   ├── src/api.ts            Typed API client
│   ├── src/terminal.css      Video-reference terminal styling
│   └── package.json
├── tests/terminal.spec.ts    Full browser/API integration test
├── scripts/                  Setup, development, test and nginx helpers
├── docs/                     Request, safety, operations and verification records
├── docker-compose.yml
├── Dockerfile
└── README.md
```

### Important local files

- `backend/trading.db` is the active local demo ledger.
- `backend/initial-smoke.db` preserves the first implementation smoke run.
- `docs/ui-terminal-desktop.png` and `docs/ui-terminal-mobile.png` are validated UI renders.
- `docs/REQUEST.md` preserves the original product request.
- `docs/SAFETY-REVIEW.md` records adversarial test findings.
- `docs/VERIFICATION.md` records commands that actually ran.
- `docs/OPERATIONS.md` covers recovery, backup and runtime limitations.
- `docs/UI-REFERENCE.md` records how the supplied video informed the interface.

## Environment variables

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy connection string; defaults to local SQLite |
| `LLM_PROVIDER` | `mock` by default; `xai` requires backend credentials |
| `XAI_API_KEY` | Server-side xAI credential; never sent to the dashboard |
| `XAI_MODEL` | Configurable model name for the xAI provider |
| `ENABLE_LIVE_TRADING` | Defaults false; does not provide a live broker implementation |
| `CORS_ORIGINS` | Explicit allowed local frontend origins |

The xAI adapter follows the [official chat-completions reference](https://docs.x.ai/developers/rest-api-reference/inference/chat-completions) and [structured-output documentation](https://docs.x.ai/developers/model-capabilities/text/structured-outputs). Paid-provider calls require your own credential and have not been verified with a paid account. Enabling an LLM does not turn mock market data into live data.

## Verification

```sh
npm test
```

This runs the backend test suite and the frontend TypeScript/production build. See `docs/SAFETY-REVIEW.md` for independent adversarial checks and `docs/VERIFICATION.md` for the actual checks performed during implementation. Tests run against isolated databases rather than resetting your demo ledger.

The latest verified state is:

- 67 backend tests passing.
- Ruff lint passing.
- Ruff formatting check passing.
- Python bytecode compilation passing.
- TypeScript and Vite production build passing.
- Browser integration test passing against a disposable real SQLite database and API.

The browser test covers START and PAUSE, an immediate cycle, one authorized paper fill, capital reconciliation, persisted research, stock-detail sources, chart filters, backtesting, order history, emergency-stop persistence after reload, retained positions and mobile overflow.

Adversarial backend tests cover high-confidence risk bypass attempts, malformed model output, invalid quantities, stale/untrusted instruments, Decimal accounting, changed approval conditions, kill state, broker rejection and timeout, malformed fills, global UNKNOWN-order lockout, provider/database/risk failures, duplicate execution across OS processes, duplicate cycles, overnight daily-loss baselines and allocation changes.

The QA subsystem also includes Hypothesis property tests for capital isolation, short-sale prevention, kill-switch enforcement and metric bounds; invalid-price/data-quality cases; a systematic browser control inventory; axe WCAG checks across every primary view; desktop/mobile screenshot baselines; and a repeatable local performance sampler. Results and limitations are maintained in [the QA matrix](docs/QA_TEST_MATRIX.md), [QA report](docs/QA_REPORT.md), [UI/UX audit](docs/UI_UX_AUDIT.md), and [performance baseline](docs/PERFORMANCE_BASELINE.md).

### Useful commands

```sh
# Backend tests and frontend build
npm test

# Browser integration (installs Chromium once if needed)
npx playwright install chromium
npm run test:ui

# Backend/build plus the complete browser QA suite
npm run test:qa

# Refresh visual baselines after intentional, reviewed UI changes
npm run test:ui:update

# Record local API/cycle/backtest timing samples
npm run benchmark

# Backend checks directly
cd backend
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m ruff check app tests
.venv/Scripts/python.exe -m ruff format --check app tests
```

## Docker

```sh
docker compose up --build
```

The web frontend is exposed on loopback port 5174 and the API on loopback port 8010. A named volume preserves the paper ledger. The compose configuration intentionally uses mock research and paper execution. Docker execution is a separate check from native startup; consult the verification record for what was exercised.

## Extending providers

- Add an LLM implementation behind `LLMProvider`, returning schema-validated proposals. Pass only the bounded research context, never broker credentials or execution capabilities.
- Add timestamped market and research providers with explicit availability and freshness semantics. Missing evidence must remain incomplete, not become fabricated facts.
- Add a broker only after reviewing paper results and tests. Preserve durable order intent, risk reauthorization, idempotency, strategy capital isolation and audit history. Unknown broker outcomes require reconciliation before further orders. Use current official API documentation and broker-specific tests.

Before any real deployment, add reviewed broker authentication, exchange calendars and corporate-action handling, reconciliation against authoritative broker state, production access control and operational monitoring. This build deliberately leaves real-money execution unavailable.

## Known limitations

- Market prices, histories, company facts and news are synthetic in the default application.
- Mock sessions may be marked open outside actual NSE hours.
- The paper fill simulator has immediate full fills; partial fills, order-book depth and intraday price impact are not modelled. Charge rates are approximations hard-coded in `backend/app/costs.py`.
- TATAMOTORS: Tata Motors has been reorganised through a demerger; check that the symbol still resolves with your data provider before relying on it.
- The backtest uses synthetic histories unless the API receives user-supplied closes; supplied provenance is not independently verified.
- The benchmark is an equal-weight buy-and-hold of the configured symbols, not the Nifty 50 index.
- Correlation, interest-rate and recession scenarios are left unavailable where the data cannot support honest precision.
- There is no login or multi-user isolation; the service is intended for loopback development.
- Persistent cycle state fails closed after an unclean shutdown and requires inspected recovery.
- No real broker reconciliation, corporate-action processing, tax/settlement model or exchange calendar is present.
- The xAI path has not been tested with a paid credential.
- PostgreSQL and running Docker containers were not exercised during this build.

## Safety statement

This software is a development and research tool. It does not provide investment advice, does not guarantee returns and is not ready to control real capital. Real broker support is a separate future phase requiring current official broker documentation, authentication review, committed order-intent semantics, reconciliation, production access controls, broker-specific tests and an independent safety review.

