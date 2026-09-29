# Phase 3B: Twelve Data NSE quote diagnosis

Probed 2026-09-28 15:52 UTC with the backend's effective Twelve Data credential and official HTTPS endpoint. The bounded script made **12 read-only HTTP requests**, then stopped when the last credit header reported **1 credit left**. It used no retries, did not print the credential or a URL containing it, and did not change a subscription. Sanitized per-request evidence is in [`PHASE_3B_MARKET.json`](PHASE_3B_MARKET.json); the reproducible probe is [`diagnose_phase3b_market.py`](../trading-platform/scripts/diagnose_phase3b_market.py).

## Finding

Twelve Data's `/symbol_search?show_plan=true` resolved all four failed symbols to NSE (`XNSE`) common stock instruments priced in INR:

| Symbol | NSE catalog match | Catalog access (`global` / individual / business) | Daily `/time_series` using `SYMBOL:NSE` |
|---|---|---|---|
| ITC | ITC Ltd. | Grow / Grow / Venture | HTTP 404, provider code 404 |
| TATAMOTORS | Tata Motors Ltd. | Grow / Grow / Venture | HTTP 404, provider code 404 |
| HDFCLIFE | HDFC Life Insurance Company Limited | Grow / Grow / Venture | HTTP 404, provider code 404 |
| RELIANCE | Reliance Industries Ltd. | Grow / Grow / Venture | HTTP 404, provider code 404 |

Every daily series error had the same sanitized provider message: “This symbol is available starting with the Grow or Venture plan. Consider upgrading now at [URL REDACTED]”. Explicit `exchange=NSE` and `interval=1day` on `/quote` produced the same error for ITC and TATAMOTORS. Previous Phase 3 evidence shows `INFY:NSE` `/quote` and daily `/time_series` both succeeded with INR/NSE identity. This rules out a general key, endpoint, or NSE syntax failure. It also shows the four instruments exist in the provider catalog. The current entitlement for this effective key does not permit those four symbols; the exact named account plan was not retained from `/api_usage` and should not be inferred from a 404 alone. Here the conclusion rests on the catalog access fields **and** the provider's explicit access-tier message.

The adapter's existing `SYMBOL:NSE` mapping should remain. There is no provider-backed quote or historical series available for those four through the current entitlement, so the application must keep reporting those live paths unavailable rather than display synthetic prices as live observations. No provider purchase or replacement was made.

## Usage and remaining scope

The first `/api_usage` response returned HTTP 200 and credit headers `api-credits-used: 1`, `api-credits-left: 7`; its field names included `plan_category`, `plan_limit`, `plan_daily_limit`, `current_usage`, and `daily_usage`, but this probe version retained only field names. The last metered response reported `api-credits-used: 7`, `api-credits-left: 1`. The search/catalog responses lacked credit headers in this run. These are point-in-time **API credit** observations, not a durable quota or proof of the named plan. Twelve Data documents that `/api_usage` costs one credit and that response credit headers report usage; credits normally reset each minute, while Basic also has a daily limit. Further live INFY end-to-end checks should inspect current headers and honor both limits before requesting quotes, history, or fundamentals. [Twelve Data usage guidance](https://support.twelvedata.com/en/articles/5713553-control-over-api-usage), [credit policy](https://support.twelvedata.com/en/articles/5615854-credits).

The official API documents `show_plan` on symbol discovery and supports `exchange` and `mic_code` request filters. The targeted probes therefore separate catalog identity and requested market from provider entitlement. [Twelve Data API documentation](https://twelvedata.com/docs).

The `/stocks` call returned HTTP 200, but this probe's sanitizer did not capture its response layout, so no catalog conclusion is drawn from that particular response. The `/symbol_search` records supply the identity and access evidence above. The probe intentionally stopped before testing `mic_code=XNSE` and an INFY daily quote variant; those would not change the explicit entitlement responses for the four blocked symbols.
