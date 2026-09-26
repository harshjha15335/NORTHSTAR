# Application Architecture & System Map

## 1. System Overview
The **NSE Research Terminal** (Northstar AI Trader) is a paper-first stock research and decision-support terminal for NSE cash equities (ITC, TATAMOTORS, HDFCLIFE, INFY, RELIANCE). It enforces an isolated ₹5,000 strategy ledger, strict mathematical invariants using `Decimal` arithmetic, deterministic pre-trade risk authorization, and multi-layer evidence synthesis.

## 2. End-to-End Architecture Flow

```
Browser (React 18 + Vite)
    │
    ▼
Hash / URL Routing (#overview, #research, #orders, #activity, #analytics, #settings)
    │
    ▼
Frontend API Client (fetch with JSON error unwrapping)
    │
    ▼ HTTP (CORS + TrustedHost + Local Mutation Protection)
FastAPI Backend (port 8010)
    │
    ├── /api/dashboard, /api/settings, /api/agent/control, /api/cycles/run,
    ├── /api/proposals, /api/orders, /api/research, /api/activity, /api/backtests/run
    │
    ▼
Orchestrator Runtime (Runtime / Cycle Coordinator)
    │
    ├── Market Provider (MockMarketDataProvider or RealMarketDataProvider via Twelve Data)
    ├── Research Provider (MockResearchProvider or RealResearchProvider via Twelve Data & NewsAPI)
    ├── Analysis Agents:
    │     ├── FundamentalAnalysisAgent
    │     ├── TechnicalAnalysisAgent (Python SMA 20/50, momentum, support/resistance)
    │     ├── NewsAnalysisAgent (Untrusted external text boundaries)
    │     ├── QuantEngine (SMA 20/50 backtest, equity curve generation)
    │     └── PortfolioRiskAgent (Concentration, sector weight, stress analysis)
    │
    ├── Decision Agent (MockAIProvider or XAIProvider Grok structured outputs)
    │
    ▼
Deterministic Risk Engine (Zero LLM reliance; purely mathematical)
    ├── Capital boundary (₹5,000 isolated ledger)
    ├── Concentration (max 20% position)
    ├── Order sizing (max 10% single order)
    ├── Cash reserve (minimum 10% retained)
    ├── Daily loss limit (2%) & total drawdown limit (10%)
    ├── Allowlist check (NSE cash equities only)
    ├── Freshness check (market observation age limit)
    ├── Price deviation limit (2% tolerance)
    ├── No short selling / positive share quantities
    └── Idempotency & duplicate pending order check
    │
    ▼
Execution Service
    ├── PaperBroker (synchronous fill simulation, zero slippage/fees)
    └── StrategyCapitalLedger (persisted positions, cash, realized/unrealized P&L)
    │
    ▼
SQLite Database (WAL mode, Foreign Keys ON, BEGIN IMMEDIATE write locks)
    ├── StrategyConfig
    ├── Positions
    ├── TradeProposals
    ├── Orders
    ├── Fills
    ├── ResearchSnapshots
    ├── PortfolioSnapshots
    ├── AgentCycles
    └── AuditEvents
```

## 3. Operating Modes & Boundaries
- **PAPER**: Autonomous research and simulated execution through `PaperBroker`. Live execution boundary preserved.
- **APPROVAL**: Autonomous research stages eligible proposals as `PENDING_APPROVAL`. User must explicitly review and authorize. Pre-execution checks re-verify market price, cash, and kill switch immediately prior to execution.
- **AUTONOMOUS**: Real-money autonomous trading is strictly disabled and rejected by the server schema.
