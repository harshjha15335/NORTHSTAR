# Backend

Run Python 3.12+ from this directory:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.lock.txt
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Startup applies the versioned Alembic migration and creates a single isolated ₹5,000 strategy. Configuration reads root or backend `.env` (backend overrides root). The database can be changed with `DATABASE_URL`; default is SQLite `trading.db`. The development server must bind only to localhost. No authentication/multi-tenant production deployment is provided.

Run `.venv/Scripts/python -m pytest` and `.venv/Scripts/python -m ruff check app tests`. Open `/docs` for the generated OpenAPI contract.

Paper fills execute synchronously with Decimal accounting and a SQLite write transaction (PostgreSQL uses the strategy row lock). Each unique proposal creates at most one persisted order. Paper broker side effects are transaction-local. An uncertain broker response is recorded UNKNOWN and blocks all new orders; no automatic retry occurs. Live brokers are deliberately unavailable, regardless of environment flags. APPROVAL mode stages proposals; approving refreshes data and risk checks, then rejects unavailable live execution. AUTONOMOUS activation is rejected.

The persistent cycle lock blocks competing processes. An unclean shutdown can leave it locked by design. Recovery requires reviewing the audit and order state and deliberately clearing `strategy_config.cycle_active` in the database; never blindly reset an uncertain execution state. The kill switch blocks orders and retains holdings.

All built-in data, news and research are labelled MOCK. The mock decision policy buys one ITC share once to exercise authorization, then holds it; it is an educational fixture, not a real investment strategy. Grok can replace only the decision provider; it receives structured research and no credentials or broker capability. Invalid research/JSON fails closed. No paid APIs are required. Real financial/news providers remain future work.

Backtests calculate a 20/50 daily moving-average strategy in Python using signals from prior closes, next-close execution and 0.1% costs per side. Supply `prices` to `/api/backtests/run` to test user-provided history, otherwise it explicitly uses synthetic history. The 51-session warmup is excluded from the benchmark comparison; date metadata is user supplied and no market calendar/provenance validation is implied. No optimization or claimed predictive value. Correlations, rate sensitivities, real benchmark series and market regime results remain unavailable rather than fabricated.

Monetary values serialize as decimal strings. Position percentage fields and portfolio `total_return` use percentage points; analytics and backtest return/win-rate/drawdown fields use fractions. Dashboard average closed gains/losses are INR; backtest averages are return fractions.

The APScheduler jobs run configurable periodic monitoring, pre-market and end-of-day cycles when enabled. Scheduler jobs never force a trade. The initial version uses one scheduler process; cycle locking safely rejects overlapping attempts in multiple workers.

xAI integration references the [official structured output documentation](https://docs.x.ai/developers/model-capabilities/text/structured-outputs) and [chat completion API reference](https://docs.x.ai/developers/rest-api-reference/inference/chat-completions). It has not been credential-tested. Set `XAI_MODEL` to a model available on your account.
