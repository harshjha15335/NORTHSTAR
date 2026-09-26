# Phase 0 — Baseline & Environment Verification

## 1. Environment Details
- **Timestamp**: 2026-09-26T14:00:00+05:30
- **Operating System**: Windows 11 (win32)
- **Node.js**: v24.16.0
- **npm**: 11.13.0
- **Python**: 3.12.4
- **Playwright**: 1.63.0
- **Repository Root**: `c:\Users\ranja\OneDrive\Documents\ChatGPT\GROK`
- **Application Path**: `trading-platform/`
- **Git Branch**: `main`
- **Git Head**: `d9d2a65 feat: complete live integration verification for real market data, news, and decision agent pipeline`
- **Working Tree**: Clean initially

## 2. Intended Startup & Test Commands
- **Install / Setup**: `npm run setup` (runs `node scripts/setup.mjs`)
- **Dev Servers**: `npm run dev` (starts FastAPI backend on `http://127.0.0.1:8010` and Vite frontend on `http://127.0.0.1:5174`)
- **Frontend Build**: `npm --prefix frontend run build` (`tsc -b && vite build`)
- **Backend Tests**: `pytest` in `backend/` using `backend/.venv/Scripts/python.exe`
- **Full Test Suite**: `node scripts/test.mjs`
- **E2E Browser Tests**: `npx playwright test`

## 3. Initial Baseline Test Results
- **Backend Pytest**: 95 passed, 1 warning in 14.82s.
- **Frontend Build**: `tsc -b && vite build` succeeded in 32.54s.
- **Playwright E2E**:
  - `accessibility.spec.ts`: PASSED (no serious/critical WCAG violations)
  - `controls.spec.ts` test 1: PASSED
  - `controls.spec.ts` test 2 (rapid duplicate cycle): FAILED (expected proposals > 0, got 0 due to DATA_MODE=live in .env without test mock data isolation in test runner)
  - `terminal.spec.ts`: FAILED (expected `initial.data_mode` to be 'MOCK', received 'LIVE' because `scripts/serve-test.py` did not explicitly enforce `DATA_MODE=mock` for deterministic test isolation)
  - `visual.spec.ts`: 2 PASSED
