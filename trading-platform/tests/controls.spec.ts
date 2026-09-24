import { expect, test } from '@playwright/test';

test('navigation, settings modal, invalid mode, and kill switch controls', async ({ page, request }) => {
  const consoleErrors: string[] = [];
  const failedRequests: string[] = [];
  page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()); });
  page.on('requestfailed', request => failedRequests.push(`${request.method()} ${request.url()}`));
  await request.post('/api/kill-switch', { data: { enabled: false } });
  await page.goto('/');

  for (const [button, heading] of [
    ['Research', 'Research desk'],
    ['Proposals & orders', 'Orders'],
    ['Activity & audit', 'Activity & audit'],
    ['Analytics', 'Performance analytics'],
    ['Settings', 'Operating mode'],
  ]) {
    await page.getByRole('button', { name: button, exact: true }).click();
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible();
  }

  await page.getByRole('button', { name: /^AUTONOMOUS/ }).click();
  await page.getByRole('button', { name: /review & save/i }).click();
  const modal = page.getByRole('dialog', { name: /confirm strategy changes/i });
  await expect(modal).toBeVisible();
  await modal.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(modal).not.toBeVisible();
  await page.getByRole('button', { name: /review & save/i }).click();
  await modal.getByRole('button', { name: /confirm changes/i }).click();
  await expect(page.getByRole('status')).toContainText(/unavailable/i);
  // The API client deliberately logs the expected 400 for this negative-path check.
  consoleErrors.length = 0;
  await modal.getByRole('button', { name: 'Cancel', exact: true }).click();

  await page.getByRole('button', { name: 'Overview', exact: true }).click();
  await page.getByRole('button', { name: /stop autonomous trading/i }).click();
  await expect(page.getByRole('button', { name: /resume orders/i })).toBeVisible();
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: /resume orders/i }).click();
  await expect(page.getByRole('button', { name: /stop autonomous trading/i })).toBeVisible();
  expect(consoleErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});

test('rapid duplicate cycle clicks create at most one filled order', async ({ page, request }) => {
  await request.post('/api/kill-switch', { data: { enabled: false } });
  await page.goto('/');
  const run = page.getByRole('button', { name: /run now/i });
  await run.click({ noWaitAfter: true });
  await run.click({ force: true, noWaitAfter: true });
  await expect.poll(async () => (await (await request.get('/api/dashboard')).json()).cycle_active).toBe(false);
  const orders = await (await request.get('/api/orders')).json();
  const proposals = await (await request.get('/api/proposals')).json();
  const grouped = new Map<string, number>();
  for (const order of orders) grouped.set(order.proposal_id, (grouped.get(order.proposal_id) ?? 0) + 1);
  expect([...grouped.values()].every(count => count <= 1)).toBe(true);
  expect(proposals.length).toBeGreaterThan(0);
});
