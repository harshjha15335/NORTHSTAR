# Phase 3 data lineage

Verified on 2026-09-27/28. Real observations are saved in `PHASE_3_PROVIDER_SMOKE.json`, `PHASE_3_INFY_CANDLES.json`, `phase3-real-calculations.json`, and `phase3-news-sample.json`.

| Value | Origin | Actual verification |
|---|---|---|
| INFY security | Twelve Data quote/history metadata | INFY / NSE / INR confirmed |
| Latest saved close 1000.20001 | Twelve Data daily close, 2026-09-25 session | Agrees with public Upstox 1000.20 to rounding; not a fresh intraday mark |
| SMA20/50/200, momentum, support/resistance | Local Python over 260 saved real candles | Independently recomputed at tolerance 1e-12 |
| Returns, equity curve, trades, drawdown | Local SMA backtest with 0.1% each-side costs | Independently replayed one actual historical dataset |
| Company/profile/statistics | Twelve Data INFY endpoints | HTTP200 and identity metadata; detailed factual completeness remains partial |
| Revenue/net income | Twelve Data income statement | Response reports USD although equity quote is INR; preserve fiscal date and reporting currency, no implicit scaling/conversion |
| News | NewsAPI headline, publisher, published time, URL | One initial result, plus three inspected results; latter classified SECTOR/MARKET/MARKET |
| AI thesis/confidence/scenarios | Configured model output | Not verified with Grok: configured host/model are Google Gemini |
| GUARD decision | Deterministic Python rules | Fixture regression verifies freshness, cash, limits and approval price recheck |
| Orders/fills | PaperBroker simulator | Fixture accounting verified; no real-data-to-paper E2E completed |

Publication time is not event time. Missing event time is null. Retrieval timestamps do not refresh market timestamps. Quote/history source records and the original quote now accompany persisted research. Frontend source links support `source_reference`, and saved snapshots retain their own mock/live labels.

Limitations: weekly trend currently uses five-observation sampling rather than calendar-week candles; full article factual support is not validated automatically; source-ID membership does not prove that a citation supports a claim. No real Grok claim-grounding audit has been possible. No three-regime real backtest has been completed.
