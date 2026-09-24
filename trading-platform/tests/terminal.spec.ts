import { test, expect } from '@playwright/test';

test('paper research, fill accounting, persistent stop, and responsive dashboard', async ({ page, request }) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/');
  await expect(page.getByRole('button', { name: /run now/i })).toBeVisible();
  const initial = await (await request.get('/api/dashboard')).json();
  expect(initial.mode).toBe('PAPER');
  expect(Number(initial.portfolio.initial_capital)).toBe(5000);
  expect(initial.data_mode).toBe('MOCK');

  await page.getByRole('button', { name: 'Start agent', exact: true }).click();
  await expect.poll(async () => (await (await request.get('/api/dashboard')).json()).scheduler_enabled).toBe(true);
  await page.getByRole('button', { name: 'Pause agent', exact: true }).click();
  await expect.poll(async () => (await (await request.get('/api/dashboard')).json()).scheduler_enabled).toBe(false);
  await page.getByRole('button', { name: /run now/i }).click();
  await expect.poll(async () => (await (await request.get('/api/orders')).json()).filter((o: { status: string }) => o.status === 'FILLED').length).toBe(1);
  const after = await (await request.get('/api/dashboard')).json();
  expect(after.positions).toHaveLength(1);
  expect(Number(after.portfolio.available_cash) + Number(after.portfolio.capital_deployed)).toBe(5000);
  expect(Number(after.portfolio.available_cash)).toBeLessThan(5000);
  expect((await (await request.get('/api/research')).json()).length).toBeGreaterThan(0);
  await expect(page.getByRole('table').getByRole('button', { name: 'ITC ↗', exact: true })).toBeVisible();
  await page.getByRole('table').getByRole('button', { name: 'ITC ↗', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('dialog')).toContainText('ITC');
  await page.getByRole('dialog').getByRole('tab', { name: 'SOURCES', exact: true }).click();
  await expect(page.getByRole('dialog')).toContainText('MOCK');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).not.toBeVisible();
  await page.getByRole('button', { name: '1D', exact: true }).click();
  await expect(page.getByRole('button', { name: '1D', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: 'ALL', exact: true }).click();
  await page.screenshot({ path: 'test-results/dashboard-desktop.png', fullPage: true });

  await page.getByRole('button', { name: 'Research', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Research desk' })).toBeVisible();
  await page.getByRole('tab', { name: 'Technicals', exact: true }).click();
  await expect(page.getByRole('tabpanel')).toContainText('Moving Averages');
  await page.getByRole('tab', { name: 'Sources', exact: true }).click();
  await expect(page.getByRole('tabpanel')).toContainText('MOCK');
  await page.getByRole('button', { name: 'Analytics', exact: true }).click();
  await page.getByRole('button', { name: 'Run backtest', exact: true }).click();
  await expect(page.getByText('SYNTHETIC HISTORY · COMPUTED BY PYTHON', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Proposals & orders', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Orders', exact: true })).toBeVisible();
  await expect(page.getByText('FILLED', { exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Overview', exact: true }).click();

  const stop = page.getByRole('button', { name: /stop autonomous trading/i });
  await stop.click();
  await expect.poll(async () => (await (await request.get('/api/dashboard')).json()).kill_switch).toBe(true);
  await page.reload();
  await expect(page.getByText(/kill switch/i).first()).toBeVisible();
  const stopped = await (await request.get('/api/dashboard')).json();
  expect(stopped.positions).toHaveLength(1);
  expect((await (await request.get('/api/orders')).json()).length).toBe(1);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: 'test-results/dashboard-mobile.png', fullPage: true });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  expect(overflow).toBe(false);
  expect(errors).toEqual([]);
});

