# UI adversarial audit results

Scope: frontend source and browser runtime only. Backend correctness is covered by the parent audit.

## Inventory

- Source-declared interactive elements: **50** (`31 button`, `2 anchor`, `9 input`, `3 select`, `2 summary`, plus `1` interactive agent module and `2` interactive SVG point declarations).
- Runtime state/control instances: **130**, keyed by application state, element type, role, and accessible name.
- Previous reported inventory: **39**.
- Additional runtime state/control instances discovered by the recursive census: **91**.
- Census artifact: the Playwright HTML report attachment named `runtime-control-inventory.json`.

## Adversarial execution

- New Playwright regression tests: **7** (six development/runtime audit tests and one production-bundle test).
- Deterministic randomized actions: **240**, seed `0x51a7`.
- Total meaningful actions in the new UI adversarial scenarios: **313**.
- Responsive widths: **9** (`320`, `375`, `390`, `768`, `1024`, `1280`, `1440`, `1920`, `2560`).
- Axe states: all six routes, settings modal at all nine widths, stock drawer, and empty research results.
- Network failure states: initial dashboard `503` with recovery and backtest `429` with retry-ready UI.
- Production bundle: built with TypeScript/Vite, served by `vite preview`, and exercised across all six routes.

## Bugs reproduced and fixed

1. **Production preview API routing:** the built preview server did not proxy `/api`, so the production bundle could not reach the backend under the same-origin deployment used by the test. Added an explicit preview proxy and a production Playwright configuration.
2. **Settings modal keyboard handling:** the confirmation dialog did not take or contain focus, did not close with Escape, and did not restore focus. Added initial focus, Tab/Shift+Tab containment, Escape handling, cleanup, and focus restoration.
3. **Stock drawer contrast:** metadata text measured 4.36–4.44:1, below the WCAG AA 4.5:1 threshold. Raised the scoped drawer metadata color while preserving the black terminal design.
4. **Backtest chart keyboard parity:** mouse hover points had no keyboard semantics. Added focusable button roles, accessible value labels, and focus/blur behavior.

## Verification

- Existing baseline independently revalidated before changes: **12/12 passed**; no `.only` or skipped tests.
- Final development-server Playwright suite: **19/19 passed** in 1.8 minutes.
- Production-bundle Playwright suite: **1/1 passed**.
- TypeScript and Vite production build: passed.
- Browser console and unexpected request failures during the 240-action chaos journey: **0**.
- Serious or critical axe violations after fixes: **0** in tested states.

The automated browser work remained paper-only. No real orders, paid provider calls, or external side effects were performed.
