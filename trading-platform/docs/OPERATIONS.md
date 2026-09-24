# Local development operations

## Safe defaults

The default broker is PaperBroker, the default mode is PAPER and the default data sources are mock providers. The ₹5,000 allocation belongs to this strategy's ledger. No live broker adapter is implemented. Setting an environment flag cannot supply the missing adapter.

Only use one local deployment for a strategy database. The database execution lock serializes writes and a persisted cycle flag prevents overlapping research cycles. Keep the API on loopback. The UI uses the Vite proxy during development and an nginx proxy in Docker.

## Kill switch and failures

The stop control updates server-side state. It blocks subsequent authorizations and does not sell holdings. An order already atomically filled before the stop is applied remains a completed order. With the synchronous paper simulator there is no external exchange order to recall.

A broker timeout or unrecognized fill must not be retried as a fresh order. Inspect the saved order, proposal, risk checks and audit trail. UNKNOWN is an unresolved outcome, not a rejection. Real broker reconciliation and timeout recovery require the separate live-adapter phase.

An unclean process exit can leave the persistent cycle flag set. This is deliberately fail-closed. Before clearing such a flag, stop all processes, back up the database and inspect cycle/order records. Do not reset flags or delete intent records merely to make another trade happen. Automatic external-order recovery is outside the paper release.

## Schema and backup

From `backend`, the migration command is:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Use `.venv/bin/python` on Unix. Migration startup and configuration are implemented in the backend. The SQLAlchemy model layer is portable in design; PostgreSQL requires an appropriate driver, integration tests and operational review before claiming production support.

For a consistent offline backup, stop the backend and copy the database together with any remaining SQLite WAL/SHM files. SQLite's backup API is preferable for an online backup. Treat strategy records and audit history as one unit.

## Accounting and simulation limits

Paper fills use the trusted simulated quote with whole shares, immediate fills and zero fees/slippage. The fill simulator is replaceable; a new simulator must have execution/accounting tests for costs, rejections and partial fills before enabling those behaviors. Backtests disclose their own cost assumptions, which differ from the zero-cost paper fill model.

No real-time exchange calendar, corporate-action adjustment, liquidity model, tax calculation or broker settlement model is claimed. Mock sessions may be open outside actual NSE trading hours and remain labelled MOCK.

## Paid model use

Store `XAI_API_KEY` only in backend environment configuration. Choose `xai` in confirmed settings after configuring the key. Provider failures and schema errors cause no trade. A live LLM interpreting synthetic research is still operating on mock evidence.

Research documents are untrusted input. Adding retrieval must not add tool access to broker methods, expose credentials to prompts, or allow returned text to become executable code.

## Verification commands

```sh
npm test
npx playwright install chromium
npm run test:ui
```

Browser tests start their own backend with a new temporary database and their own Vite server. Stop any local demo using ports 8010/5174 before running them. They do not reuse or reset an existing strategy database. Screenshots and failure traces are written under `test-results`.

Docker configuration can be checked without running it:

```sh
docker compose config --quiet
```

Running the containers requires a working Docker daemon.
