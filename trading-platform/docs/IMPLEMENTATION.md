# Implementation plan

This application lives in its own directory to preserve the existing ASTFLOW project and its uncommitted work. The original requirements are retained in REQUEST.md.

1. Establish Python configuration, SQLAlchemy persistence, migrations and validated schemas.
2. Implement isolated strategy accounting, positions, paper orders and fills.
3. Add timestamped mock market data and research; rank the configured universe.
4. Calculate technical indicators, backtests and portfolio scenarios in Python.
5. Add structured mock and xAI decision providers with untrusted-document boundaries.
6. Enforce deterministic risk checks, durable intent, idempotency and serialized execution.
7. Orchestrate research cycles, position monitoring, scheduler and API.
8. Connect a React dashboard to the API, including research, approval and settings workflows.
9. Verify risk rejection and failure paths, accounting, API behavior, frontend compilation and the working demo.
10. Document setup, operations, extension boundaries and remaining production prerequisites.

Real brokerage implementation is a separate future phase. APPROVAL and AUTONOMOUS configuration never substitutes a paper broker for a live broker and never enables live execution in this development version.

## Acceptance checks

- A clean database starts in PAPER with ₹5,000 strategy capital.
- One cycle persists research, structured decisions, individual risk results and audit events.
- An eligible simulated fill updates cash and positions atomically.
- Unsafe proposals fail closed, including malformed model output and unavailable evidence.
- No cycle or model can change the configured risk policy or access broker credentials.
- Kill switch is stored in the backend and blocks execution without liquidating holdings.
- Charts and analytics use persisted observations; mock provenance remains visible.
- Automated tests cover capital isolation, duplicate execution, changed approval conditions and provider failures.
