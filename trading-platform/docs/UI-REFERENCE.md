# Video reference implementation

Reference: `Recording 2026-09-24 144348.mp4` supplied by the user (40.1 seconds). Dashboard close-ups were inspected from extracted frames, particularly frame-06 and frame-07 under `docs/reference`. The video is a visual reference, not an instruction to adopt its trading claims, broker behavior or displayed financial figures.

## Observed visual structure

- Nearly black page and panels; fine gray outlines and square corners.
- Monospace type throughout, uppercase section labels and prominent balance numbers.
- Thin horizontal product/status header rather than a wide sidebar.
- Compact top summary strip.
- Large white-line balance chart on the left and timestamped activity on the right.
- Small ledger metrics below the chart, then a row of distinct agent modules.
- Muted green gains and pink losses; restrained color elsewhere.

## Implemented

The overview now follows this hierarchy: balance and P&L strip, chart/activity columns, strategy ledger, positions, latest decision, recent trades and six real research-stage modules. Long decision explanations are expandable. The unrelated hero and sidebar layout are removed.

Chart windows use stored timestamps and values, including one-snapshot and no-data states. Position selection opens a stock drawer containing the actual holding, original thesis, invalidation conditions, proposal, research and sources. Backend audit events refresh every two seconds; activity is never manufactured. Stage cards display their last recorded event.

START enables scheduled research. PAUSE disables future scheduled cycles and lets any active cycle finish. STOP disables scheduling and enables the backend kill switch. RUN NOW uses the existing cycle endpoint. Emergency stop remains independent of cycle busy state. PAPER and MOCK labels remain visible.

Reference-specific subscription charges, survival runway, prediction-market plots and fictional agent personalities were not populated with invented application data. Their layout is adapted to the implemented NSE strategy ledger and research stages.

## Verification

- Backend: 67 tests pass; Ruff passes.
- Frontend: TypeScript and production build pass.
- Browser integration covers scheduler start/pause, real paper cycle, stock drawer and source tab, chart range selection, research/backtesting/orders, emergency stop persistence and mobile overflow.
- The desktop and mobile renders are compared with the supplied video frames. Source material is a compressed, cropped recording, so this is a reconstruction of its visual hierarchy rather than a pixel-perfect reproduction of an available original webpage.
