# Performance baseline

Measured 2026-09-24 with FastAPI `TestClient`, SQLite in a disposable local database, mock providers, and `PaperBroker`. Values are development regression baselines, not production SLAs.

| Operation | Samples | Median | p95 | Maximum |
|---|---:|---:|---:|---:|
| Dashboard API | 25 | 8.83 ms | 12.10 ms | 18.40 ms |
| Activity API | 25 | 5.32 ms | 9.96 ms | 11.33 ms |
| Complete mock agent cycle | 5 | 582.83 ms | 626.33 ms | 628.48 ms |
| SMA 20/50 backtest | 10 | 72.27 ms | 99.07 ms | 135.83 ms |

Run `npm run benchmark` to repeat the sample. Raw results are written to the ignored `test-results/performance-baseline.json`. Compare like-for-like hardware and provider modes; network-backed market/news/xAI timings are expected to differ materially.
