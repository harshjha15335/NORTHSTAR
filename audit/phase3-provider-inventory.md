# Phase 3 provider inventory

Inspected 2026-09-27. This inventory describes the code and effective configuration;
it does not infer successful real data retrieval from fixture tests.

| Capability | Implementation | Destination / operation | Verification boundary |
|---|---|---|---|
| Synthetic quotes/history | `backend/app/market_data.py`, `MockMarketDataProvider` | Local deterministic values | No external data |
| Live quotes | `RealMarketDataProvider` | Twelve Data `/quote`, requested `SYMBOL:NSE` | NSE/INR identity must validate; paid plan availability is separate |
| Live history | `RealMarketDataProvider` | Twelve Data `/time_series` | Validated OHLCV and instrument metadata; provider access required |
| Fundamentals | `backend/app/research.py`, `RealResearchProvider` | Twelve Data `/profile`, `/statistics`, `/income_statement` | Structured fields only; absent fields are not invented |
| Company news | `RealResearchProvider` | NewsAPI `/v2/everything` | External article metadata, deduplicated and URL-filtered |
| Synthetic proposals | `backend/app/agents.py`, `MockAIProvider` | Local deterministic proposal | Cannot verify Grok |
| Configurable LLM proposals | `XAIProvider` | Configurable OpenAI-compatible `/chat/completions` | Class name alone does not establish actual vendor |
| Paper execution | PaperBroker | Internal simulated orders and ledger | No real broker integration |

## Adapter configuration and failure behavior

These are code defaults, which environment configuration can override. Cache entries are process-local, keyed by operation and symbol (history additionally by interval and requested length). Expired entries are reloaded; loader failure does not return stale data or mock substitutes.

| Adapter | Credential / authentication | Default request timeout | Retry policy | Default cache TTL |
|---|---|---|---|---|
| Twelve Data quote/history | `TWELVE_DATA_API_KEY`, `apikey` query parameter | 10 seconds | Up to four requests for HTTP 429, with 8-second waits; other HTTP/transport failures fail | Quote 30 seconds; history 3,600 seconds |
| Twelve Data fundamentals | Same credential / authentication | 10 seconds per endpoint | Same 429 policy; three endpoints per successful cache load | 900 seconds |
| NewsAPI | `NEWS_API_KEY`, `apiKey` query parameter | 10 seconds | One attempt | 900 seconds |
| External AI | `XAI_API_KEY`, Bearer header; endpoint `XAI_BASE_URL`, model `XAI_MODEL` | 30 seconds | Default three retries for 429, 5xx and transport failure; capped Retry-After or exponential delay | No proposal cache |

The Twelve Data retry loop currently also waits after the final 429 response, so its four-response rate-limit path includes 32 seconds of sleep. This is bounded but adds avoidable latency; no real 429 latency was measured. Timeout and TTL controls are `PROVIDER_TIMEOUT_SECONDS`, `MARKET_CACHE_TTL_SECONDS`, `HISTORY_CACHE_TTL_SECONDS`, `RESEARCH_CACHE_TTL_SECONDS`; AI controls use `XAI_TIMEOUT_SECONDS` and `XAI_MAX_RETRIES`.

## LLM identity discovered

The effective configured endpoint at inspection was
`https://generativelanguage.googleapis.com/v1beta/openai`, with model
`gemini-3.5-flash-lite`. The existing compatibility branch selected JSON-object
output for that Google endpoint, while the official xAI path uses JSON-schema
output. A credential was present under the application's generic historical
`XAI_API_KEY` setting; its name is **not evidence of an xAI credential**.

No key value was printed. No credential was transferred to another vendor.
The real-xAI smoke check refused this configuration before networking. Thus real
Grok credentials, Grok model access, and real Grok proposal generation remain
unverified. See `phase3-xai-results.json` for the zero-request blocked result.

## Opt-in integration checks

`trading-platform/live-tests/` is outside the ordinary backend test collection,
avoiding the default suite's mock configuration overrides. Run from
`trading-platform` with its backend Python environment:

```powershell
$env:RUN_LIVE_PROVIDER_TESTS = '1'
./backend/.venv/Scripts/python.exe -m pytest live-tests -q
Remove-Item Env:RUN_LIVE_PROVIDER_TESTS
```

Each market/news smoke performs one request, with no retries or redirects, and
requires paper mode and the exact official HTTPS endpoint. Missing market/news
credentials skip. The Grok smoke requires a Grok model and official xAI endpoint;
misconfiguration fails visibly. The Grok script caps its tiny connectivity
response at 32 tokens. These are connectivity/schema checks, not a complete
research or trading pipeline, freshness certification, or fundamental coverage
test. The news check permits a successful empty result and makes no fresh-news
claim from it.

New market/news checks were collected with opt-in disabled only; no additional
provider calls were made during their creation. Separate real-provider probe
results belong in the phase 3 execution report, rather than being inferred here.
