import { defineConfig } from '@playwright/test';

const python = process.platform === 'win32' ? 'backend\\.venv\\Scripts\\python.exe' : 'backend/.venv/bin/python';
export default defineConfig({
  testDir: './tests',
  timeout: 45_000,
  workers: 1,
  expect: { toHaveScreenshot: { animations: 'disabled', maxDiffPixelRatio: 0.015 } },
  reporter: [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]],
  outputDir: 'test-results/artifacts',
  use: {
    baseURL: 'http://127.0.0.1:5174',
    viewport: { width: 1440, height: 1050 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  webServer: [
    { command: `"${python}" scripts/serve-test.py`, url: 'http://127.0.0.1:8010/api/dashboard', timeout: 60_000, reuseExistingServer: false },
    { command: 'npm --prefix frontend run dev', url: 'http://127.0.0.1:5174', timeout: 60_000, reuseExistingServer: false },
  ],
});
