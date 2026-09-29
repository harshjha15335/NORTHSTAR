# Northstar Phase 2 adversarial audit

**Date:** 2026-09-26  
**Application:** `GROK/trading-platform`  
**Safety boundary:** PAPER broker only; live execution disabled

## Previous baseline revalidated

The reported baseline was independently rerun before the adversarial changes. The backend executed **102/102 tests**, with no skips, xfails, or `.only` markers. The browser suite executed **12/12 tests**. TypeScript compilation and the Vite production build passed. FastAPI exposed the reported **15 OpenAPI operations**. The only baseline warning was Starlette's deprecated `httpx` TestClient compatibility layer.

The prior 39-control inventory described control families and did not count every state-specific runtime instance. A fresh source scan found **50 interactive declarations**. Recursive browser discovery found **130 state-labelled runtime control instances**, or **91 more instances** than the previous inventory.

## Adversarial work executed

- **10,521 Schemathesis-generated cases** across all 15 operations in two runs. The first 6,243-case attack found ten contract failures. After remediation, 4,278/4,278 cases passed across coverage, fuzzing, and stateful phases.
- **19 simultaneous state-changing requests** across 2-, 5-, and 10-way approval attacks plus an approve/reject race. Existing two-thread and two-process locking tests also remained active.
- **313 meaningful browser actions**, including a deterministic 240-action journey using seed `0x51a7`.
- Nine responsive widths: 320, 375, 390, 768, 1024, 1280, 1440, 1920, and 2560 pixels.
- Axe checks across six routes, the settings modal at every width, stock drawer, empty research results, and error states.
- Browser refresh/history torture, request aborts, 429 and 503 recovery, keyboard-only navigation, modal/drawer focus containment, rapid clicks, and built-bundle testing.
- Provider failure matrices covering Twelve Data, NewsAPI, and xAI: HTTP 400/401/403/404/429/500/502/503, timeouts, connection failure, invalid JSON, HTML, empty/missing data, malformed and non-finite values, schema-invalid LLM text, and prompt injection.
- Independent Decimal accounting, SQLite WAL/foreign keys, stale cycle recovery, capital boundaries, explicit approval, idempotency, technical indicator windows, and flat-market backtest calculations.

## Bugs discovered and fixed

Twelve confirmed defects or hardening gaps were reproduced and fixed:

1. Explicitly approved APPROVAL-mode proposals were re-staged as pending and could never fill. Execution now stages only unapproved proposals.
2. A process restart could leave `cycle_active` locked. Startup now fails interrupted cycles, records a system error, and clears the stale lock without clearing the kill switch.
3. Technical analysis accepted insufficient or invalid history. It now requires 200 finite positive closes.
4. Twelve Data and NewsAPI rejection bodies could propagate hostile text or echoed credentials. Provider-facing errors are now sanitized.
5. Missing, negative, non-finite, or malformed quote/candle fields could escape as raw parsing errors. They now fail as bounded `ProviderError` responses.
6. News source URLs accepted active schemes or embedded credentials. Only ordinary HTTP/HTTPS URLs with a hostname and no credentials survive.
7. The production preview did not proxy `/api`, so the built bundle could not use the backend under the tested same-origin layout.
8. The settings confirmation dialog lacked Escape handling, focus trapping, initial focus, and focus restoration.
9. Stock-drawer metadata contrast measured 4.36–4.44:1, below WCAG AA's 4.5:1 target.
10. Backtest SVG hover points were inaccessible from the keyboard.
11. The kill-switch schema coerced numeric and string values to booleans; `{"enabled": 0}` could disable the switch. It now requires a strict JSON boolean.
12. OpenAPI omitted legitimate 400, 404, 409, and 503 outcomes, causing generated contract clients to treat normal failures as undocumented. Route response contracts now include them.

Two subprocess safety tests also depended on the caller's working directory. Their child-process `PYTHONPATH` is now resolved from the test file, making the tests portable to the authoritative GROK checkout.

## Financial and state invariants

No financial invariant violation survived the audit. Concurrent approval produces one fill and one terminal winner. Approve/reject races produce one terminal transition. Repeated ₹0.10 transactions preserve exact Decimal cash and cost basis. Cash remains non-negative, the ₹5,000 authority remains isolated, unsupported or tampered AUTONOMOUS mode fails closed, the kill switch prevents execution, and PaperBroker remains the only broker.

SQLite runs with WAL and foreign keys enabled in isolated test databases. Restart recovery preserves the kill switch and persisted state. No user database was used for stress or fuzz testing.

## Provider and security results

The provider/security suite executed **51 explicit failure cases** plus prompt-injection and hostile-URL trust-boundary cases. No mock data is substituted when a live provider fails. React continues to render provider text as escaped text. Source links are protocol/host validated. Default CORS allows only the local frontend origins. Static inspection found no application `dangerouslySetInnerHTML`, `eval`, request-controlled subprocess, path traversal, or request-driven SSRF path.

`npm audit` reported zero vulnerabilities, `pip check` passed, and a credential-pattern scan found no secrets. Semgrep, Gitleaks, Trivy, and OWASP ZAP were unavailable in the environment. `pip-audit` did not finish before its runner timeout, so Python vulnerability scanning is inconclusive rather than passed. No Twelve Data, NewsAPI, or xAI credentials were configured; real provider smoke tests were therefore not performed.

## Final verification

- Backend: **172 passed**, zero skipped, one known Starlette deprecation warning.
- Ruff: passed.
- TypeScript and Vite production build: passed.
- Development-server Playwright: **19/19 passed**.
- Production-bundle Playwright: **1/1 passed**.
- Schemathesis remediation run: **4,278/4,278 passed** across all 15 operations.
- Serious/critical axe findings after fixes: zero in the tested routes and states.
- Console errors and unexpected request failures in the deterministic chaos journey: zero.
- New regression test definitions: **29** (22 backend, 7 browser), expanding to **77 executed cases** through parameterization.

Schemathesis still warns that approval/rejection have no API link that creates a pending proposal for its state machine, and that several operations need valid state-specific seed data to reach their success paths. Dedicated integration/race tests cover those paths, but OpenAPI link metadata remains a limitation.

## Remaining limitations and human-only blockers

1. Live provider behavior, entitlements, delay semantics, and real Grok responses remain unverified without server-side `TWELVE_DATA_API_KEY`, `NEWS_API_KEY`, and `XAI_API_KEY` credentials.
2. Semgrep, Gitleaks, Trivy, and OWASP ZAP were unavailable; `pip-audit` timed out.
3. The Starlette/httpx compatibility warning remains until the dependency stack migrates.
4. Production deployment concerns such as authentication, TLS termination, multi-user authorization, and operational monitoring are outside this local paper-trading application's tested boundary.

The evidence supports continued extended autonomous **paper** testing. It does not establish readiness for public production deployment or real-money trading.
