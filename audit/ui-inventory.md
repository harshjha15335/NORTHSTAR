# Phase 4 — UI Interaction Inventory

| PAGE | ELEMENT / ROLE | LABEL | PURPOSE | HANDLER | API REQUEST | EXPECTED RESULT | STATUS |
|---|---|---|---|---|---|---|---|
| Header | button | Refresh data | Refresh latest data marks | `refresh()` | GET `/api/dashboard`, `/api/research`, etc. | Polled state updates immediately | PASS |
| Toolbar | button | Overview | Navigate to overview tab | `setView('overview')` | N/A | Changes view, updates URL to `#overview` | PASS |
| Toolbar | button | Research | Navigate to research desk | `setView('research')` | N/A | Changes view, updates URL to `#research` | PASS |
| Toolbar | button | Proposals & orders | Navigate to orders & approval queue | `setView('orders')` | N/A | Changes view, updates URL to `#orders` | PASS |
| Toolbar | button | Activity & audit | Navigate to audit log | `setView('activity')` | N/A | Changes view, updates URL to `#activity` | PASS |
| Toolbar | button | Analytics | Navigate to analytics & backtest | `setView('analytics')` | N/A | Changes view, updates URL to `#analytics` | PASS |
| Toolbar | button | Settings | Navigate to strategy settings | `setView('settings')` | N/A | Changes view, updates URL to `#settings` | PASS |
| Toolbar | button | Start agent | Start scheduled monitoring loop | `control('START')` | POST `/api/agent/control` | Enables scheduler, updates status to IDLE/RUNNING | PASS |
| Toolbar | button | Pause agent | Pause scheduled monitoring loop | `control('PAUSE')` | POST `/api/agent/control` | Pauses scheduler, updates status to PAUSED | PASS |
| Toolbar | button | Stop agent | Stop agent and enable kill switch | `control('STOP')` | POST `/api/agent/control` | Activates kill switch, cancels pending orders | PASS |
| Toolbar | button | Run now | Trigger immediate cycle | `runNow()` | POST `/api/cycles/run` | Scans universe, analyzes candidates, evaluates trades | PASS |
| Overview | button[role=button] | 1D, 1W, 1M, 3M, ALL | Select balance history window | `setRange(r)` | In-memory filter | Re-slices chart coordinates for selected timeframe | PASS |
| Overview | button | Symbol ↗ | Open symbol intelligence drawer | `onStock(symbol)` | N/A (drawer state) | Opens modal drawer with stock analysis | PASS |
| Overview | button | FULL LOG ↗ | Jump from activity preview to full log | `onNavigate('activity')` | N/A | Navigates to `#activity` | PASS |
| Overview | button | ALL ORDERS ↗ | Jump from trade preview to orders | `onNavigate('orders')` | N/A | Navigates to `#orders` | PASS |
| Overview | div[role=button] | SCOUT / WIRE / SIGNAL | Jump to Research Desk | `onNavigate('research')` | N/A | Navigates to `#research` | PASS |
| Overview | div[role=button] | ANALYST | Jump to Research Desk | `onNavigate('research')` | N/A | Navigates to `#research` | PASS |
| Overview | div[role=button] | QUANT | Jump to Performance Analytics | `onNavigate('analytics')` | N/A | Navigates to `#analytics` | PASS |
| Overview | div[role=button] | GUARD | Jump to Proposals & Orders | `onNavigate('orders')` | N/A | Navigates to `#orders` | PASS |
| Drawer | button | Close stock details | Close stock drawer | `onClose()` | N/A | Closes drawer, returns focus to previous element | PASS |
| Drawer | button | ANALYZE | Trigger deep analysis on stock | `analyze()` | POST `/api/research/{symbol}/analyze` | Generates fresh research bundle and decision | PASS |
| Drawer | tab | Overview, Proposal, etc. | Switch drawer layer tabs | `setTab(tab)` | N/A | Renders selected layer data fields | PASS |
| Research | input | Search research | Filter list by symbol | `setQuery(val)` | N/A | Real-time symbol filtering | PASS |
| Research | button | Clear search / Clear filter | Reset search query | `setQuery('')` | N/A | Restores full research list | PASS |
| Research | tab | Fundamentals, Technicals, etc. | Select evidence layer | `setTab(tab)` | N/A | Renders evidence fields or sources | PASS |
| Orders | button | Approve after recheck | Approve pending proposal | `onDecision(id, 'approve')` | POST `/api/proposals/{id}/approve` | Re-evaluates risk; fills or reports rejection | PASS |
| Orders | button | Reject | Reject pending proposal | `onDecision(id, 'reject')` | POST `/api/proposals/{id}/reject` | Marks proposal REJECTED | PASS |
| Activity | tab | ALL, CYCLE, RISK, ORDERS, AI | Filter audit event types | `setFilter(f)` | N/A | Filters audit event list by category | PASS |
| Activity | input | Filter audit events | Search audit messages/symbols | `setQuery(val)` | N/A | Real-time audit log search | PASS |
| Analytics | select | Symbol selector | Select asset for backtest | `setSymbol(e.target.value)` | N/A | Sets symbol for backtest request | PASS |
| Analytics | input | Start date / End date | Set backtest time window | `setStart`, `setEnd` | N/A | Sets dates with min/max constraints | PASS |
| Analytics | button | Run backtest | Execute SMA 20/50 backtest | `runBacktest()` | POST `/api/backtests/run` | Computes backtest, displays metrics and SVG curve | PASS |
| Settings | button | PAPER / APPROVAL / AUTONOMOUS | Select operating mode | `set('mode', m)` | N/A | Updates draft mode; triggers confirm requirement | PASS |
| Settings | checkbox | Universe checkboxes | Add/remove symbol from universe | `set('universe', ...)` | N/A | Updates draft universe | PASS |
| Settings | input | Number inputs | Adjust risk thresholds | `set(field.key, val)` | N/A | Updates draft risk settings | PASS |
| Settings | button | Review & save | Open confirmation modal | `setConfirmOpen(true)` | N/A | Displays confirmation dialog | PASS |
| Settings | button | Cancel | Cancel settings changes | `setConfirmOpen(false)` | N/A | Closes modal without saving | PASS |
| Settings | button | Confirm changes | Save settings to server | `confirmSave()` | PUT `/api/settings` | Persists changes to SQLite database | PASS |
| Footer | button | Stop autonomous trading / Resume orders | Toggle global kill switch | `kill()` | POST `/api/kill-switch` | Updates kill switch, cancels pending orders | PASS |
