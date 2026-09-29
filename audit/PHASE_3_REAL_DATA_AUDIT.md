# Phase 3 real provider audit

Execution dates: 2026-09-27 and 2026-09-28. The local configuration remains MOCK data with PAPER execution. Real probes were explicit read-only requests. No production database state, broker credential, live order, or provider configuration was changed.

## Actual external evidence

**12 provider requests executed:** five quote requests, one symbol search, one daily-history request, three fundamental endpoints, and two NewsAPI queries. This excludes the independent public web sanity check. No real Grok request was sent.

| Symbol | Requested mapping | Quote result | Actual identity validation |
|---|---|---|---|
| ITC | ITC:NSE | 404 | Blocked |
| TATAMOTORS | TATAMOTORS:NSE | 404 | Blocked; corporate-action/current symbol requires provider resolution |
| HDFCLIFE | HDFCLIFE:NSE | 404 | Symbol search confirms HDFC Life / NSE / INR, but quote unavailable |
| INFY | INFY:NSE | 200 | INFY / NSE / INR |
| RELIANCE | RELIANCE:NSE | 404 | Blocked |

These 404s establish unavailable responses, not their precise entitlement cause. Do not infer that all credentials are invalid or silently switch exchange/security.

INFY returned 260 daily candles and HTTP200 profile, statistics and income-statement responses. Ten independent numerical comparisons passed (six technical and four backtest comparisons; tolerance 1e-12). One historical dataset/backtest was exercised, not all requested regimes. The saved closing value 1000.20001 agrees with [Upstox's public INFY quote](https://upstox.com/stocks/infosys-limited-share-price/) of 1000.20 for September 25. This is a session-date/scale sanity check, not tick-level certification.

The income statement reports **USD**, while the stock quote/statistics report **INR**. Summaries now explicitly retain reporting currency, fiscal date and unscaled provider values. Complete units for every available financial metric, management guidance, catalysts and competitive claims remain unverified; missing fields stay unavailable.

NewsAPI returned one article in the initial minimal query. A later three-result sample was manually classified from titles/URLs as one SECTOR story and two MARKET stories. None establishes direct HDFCLIFE factual evidence. Results are saved without keys. The adapter now assigns zero importance to results without a company name match and warns against company-specific use. Name matching is a conservative heuristic, not a semantic relevance guarantee.

## Credential and Grok boundary

Twelve Data and NewsAPI credentials are CONFIGURED and returned successful authenticated data for at least one request. The historical `XAI_API_KEY` setting is CONFIGURED, but the actual endpoint is Google's `generativelanguage.googleapis.com/v1beta/openai`, model `gemini-3.5-flash-lite`. This is **not Grok**. The opt-in Grok probe blocked before network access, and no key was sent to a different vendor.

Grok calls: 0. Real AI factual claims audited: 0. Unsupported real AI claims and citation mismatches: **not assessed**, not zero proven. Full real research cycles: 0. Real-data-to-paper execution cycles: 0. No partial successes are described as end-to-end success.

## Repairs completed

1. Strict returned quote/history identity, exchange and currency validation.
2. OHLC consistency, nonnegative/integer volume, future/duplicate/unordered candle validation and correct intraday timezone handling.
3. Sanitized HTTP error responses that could echo provider secrets.
4. Reporting-currency/fiscal-date preservation for fundamentals.
5. News timestamp/type checks and unknown event time kept null.
6. News relevance down-ranking and explicit evidence limitations.
7. Failed scanner symbols retained as UNAVAILABLE while other symbols can proceed.
8. Server-assigned proposal timestamps and a 15-minute approval expiry guard; current P2 still controls risk and fill accounting.
9. Live backtests respect actual candle dates and report effective range; live results no longer inherit synthetic provenance.
10. Saved quote/history provenance and frontend source links/labels corrected; confidence labelled heuristic and scenarios assumptions.
11. Live historical-provider failures return a sanitized, documented HTTP503 from backtests; no synthetic fallback or misleading successful result.

These are eleven grouped defects/gaps; they do not imply all Phase 3 requirements are proven. Offline provider/guard tests and opt-in live smoke tests were added. Ordinary tests make no paid requests. Secrets remain server-side; .env is Git-ignored, not tracked, and historical filename inspection found no committed .env. This is not a comprehensive historical secret scan.

## Regression results — September 28

- Backend: **186 passed**, including 14 new Phase 3 boundary/guard cases; Ruff clean. One existing Starlette/httpx deprecation warning remains.
- TypeScript compilation and Vite production build passed.
- Production-bundle browser test: **1 passed**; all routes served and API connectivity exercised.
- Development browser suite: initial **18 passed, 1 timeout**. Trace confirmed the combined accessibility matrix exceeded its 45-second total budget while its assertions passed. It was split without removing scans; **both replacement tests passed** (28.2s and 23.4s). Thus all 20 current test definitions were covered across the original run and targeted rerun, rather than claiming a new single-run 20/20 result.
- Opt-in integration collection with opt-in disabled: **3 skipped**, as intended. These skips are not live-provider passes.
- Targeted offline Schemathesis: **90 passing generated examples across 3 operations** (approval, manual analysis, backtest), with zero server-error or response-contract failures. The initial all-checks run flagged business-rule HTTP400 rejections as positive-data failures. The final probe explicitly checks server errors, documented statuses, content type, headers and response schema; dynamic allowlist and cross-field business rules are covered by dedicated backend tests. This is not a complete OpenAPI input-semantics certification. The earlier Phase 2 4,278-case run was not repeated.
- Saved real INFY dataset: **10 independent numerical comparisons passed**; no additional paid requests made by regression checks.

Reproduction: run `npm run test:qa` in `trading-platform`; run `npx playwright test --config playwright.production.config.ts` for the built bundle. The optional targeted contract probe is `backend/.venv/Scripts/python.exe -m pytest audit/test_phase3_contracts.py -q --hypothesis-show-statistics` and requires the already-installed Schemathesis development tool.

## Verification matrix

| Boundary | Status | Evidence |
|---|---|---|
| Market | PARTIAL — VERIFIED WITH REAL PROVIDER for INFY only | 1/5 quotes; HDFCLIFE identity search only |
| Historical | PARTIAL — VERIFIED WITH REAL PROVIDER | 260 INFY daily candles |
| Fundamentals | PARTIAL — VERIFIED WITH REAL PROVIDER | INFY endpoints; currency discrepancy preserved; completeness/units partial |
| News | PARTIAL — VERIFIED WITH REAL PROVIDER | Four returned records across two requests, possible overlap; three classified |
| Grok | BLOCKED — actual xAI configuration/credential required | Google endpoint must not be labelled Grok |
| GUARD | VERIFIED USING PROVIDER FIXTURE | Expired/future proposal rejected; P2 approval recomputes cash/fill |
| Paper execution | VERIFIED USING PROVIDER FIXTURE | No external broker calls |
| Real execution | DISABLED / NOT TESTED | PaperBroker hardwired; live adapters throw |

## Remaining blockers and limits

Two external-access blocker categories remain: quote availability for four symbols and actual Grok endpoint/model/account configuration. Put credentials only in `trading-platform/backend/.env`; never paste them into chat. For actual Grok configure `XAI_BASE_URL=https://api.x.ai/v1`, a supported Grok model, and a credential issued for that account. Do not reuse the existing Google credential for xAI.

Opt-in smoke checks: from `trading-platform`, set `RUN_LIVE_PROVIDER_TESTS=1` and run `backend/.venv/Scripts/python.exe -m pytest live-tests -q`. They perform minimal read-only requests. Expect an explicit failure for unavailable HDFCLIFE or a non-xAI configuration. Default collection skips cleanly.

No real p95 latency estimate is justified by these samples. Quote request latency ranged 343–1109ms; history 438ms; fundamentals 343–563ms; news 1297–1313ms. No natural 429 occurred. No deliberate quota exhaustion. Fixture tests cover rate limiting.

Full live UI trace, live Grok hallucination/citation audit, multi-regime backtest, all-symbol ranking and live-data-to-paper E2E remain **NOT VERIFIED**. Offline tests prove structural boundaries, not external truth. Phase 3 remains partially blocked and is not certified complete or production ready.
