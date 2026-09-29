import { defineConfig } from '@playwright/test'

const python = process.platform === 'win32' ? 'backend\\.venv\\Scripts\\python.exe' : 'backend/.venv/bin/python'

export default defineConfig({
  testDir: './tests',
  testMatch: /production\.spec\.ts/,
  timeout: 60_000,
  workers: 1,
  reporter: [['list']],
  use: { baseURL: 'http://127.0.0.1:4174', viewport: { width: 1440, height: 1050 }, trace: 'retain-on-failure' },
  webServer: [
    { command: `"${python}" scripts/serve-test.py`, url: 'http://127.0.0.1:8010/api/dashboard', timeout: 60_000, reuseExistingServer: false },
    { command: 'npm --prefix frontend run build && npm --prefix frontend run preview', url: 'http://127.0.0.1:4174', timeout: 120_000, reuseExistingServer: false },
  ],
})
