# Phase 10 & 11 — API Endpoint Matrix

| METHOD | ENDPOINT | FRONTEND CALLER | VALID TEST CASE | INVALID TEST CASE | EXPECTED STATUS | ACTUAL STATUS |
|---|---|---|---|---|---|---|
| GET | `/api/health` | Deployment / Monitoring | Direct GET | N/A | 200 OK | 200 OK (PASS) |
| GET | `/api/settings` | `api.settings()` | Direct GET | N/A | 200 OK | 200 OK (PASS) |
| PUT | `/api/settings` | `api.updateSettings()` | Valid settings + `confirm: true` | Missing `confirm: false` -> 400; Negative capital -> 422; Invalid universe -> 422; Autonomous mode -> 400 | 200 / 400 / 422 | 200 / 400 / 422 (PASS) |
| POST | `/api/kill-switch` | `api.killSwitch()` | `{"enabled": true/false}` | Missing `enabled` -> 422; Invalid type -> 422 | 200 / 422 | 200 / 422 (PASS) |
| POST | `/api/agent/control` | `api.agentControl()` | `{"action": "START" / "PAUSE" / "STOP"}` | Action while kill switch enabled -> 409; Invalid action -> 422 | 200 / 409 / 422 | 200 / 409 / 422 (PASS) |
| POST | `/api/cycles/run` | `api.runCycle()` | Direct POST when idle | Cycle already active -> 409; Kill switch active -> 409 | 200 / 409 | 200 / 409 (PASS) |
| POST | `/api/proposals/{proposal_id}/approve` | `api.approve()` | Valid pending proposal | Nonexistent ID -> 404; Already resolved -> 409 | 200 / 404 / 409 | 200 / 404 / 409 (PASS) |
| POST | `/api/proposals/{proposal_id}/reject` | `api.reject()` | Valid pending proposal | Nonexistent ID -> 404; Not pending -> 409 | 200 / 404 / 409 | 200 / 404 / 409 (PASS) |
| GET | `/api/research` | `api.research()` | Direct GET | N/A | 200 OK | 200 OK (PASS) |
| POST | `/api/research/{symbol}/analyze` | `api.analyzeSymbol()` | Valid symbol in universe | Non-allowlisted symbol -> 400; Empty symbol -> 400 | 200 / 400 | 200 / 400 (PASS) |
| GET | `/api/activity` | `api.activity()` | Direct GET | N/A | 200 OK | 200 OK (PASS) |
| GET | `/api/proposals` | `api.proposals()` | Direct GET | N/A | 200 OK | 200 OK (PASS) |
| GET | `/api/orders` | `api.orders()` | Direct GET | N/A | 200 OK | 200 OK (PASS) |
| GET | `/api/dashboard` | `api.dashboard()` | Direct GET | N/A | 200 OK | 200 OK (PASS) |
| POST | `/api/backtests/run` | `api.runBacktest()` | Valid symbol, strategy, 90-3650 days | Unsupported strategy -> 400; Period < 90 days -> 400; End < Start -> 400; NaN prices -> 422 | 200 / 400 / 422 | 200 / 400 / 422 (PASS) |
