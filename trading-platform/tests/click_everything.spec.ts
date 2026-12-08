import { expect, test } from '@playwright/test';

test('click and exercise every interactive UI element across all screens', async ({ page, request }) => {
  const consoleErrors: string[] = [];
  page.on('console', msg => {
    if (msg.type() === 'error' && !msg.text().includes('400')) {
      consoleErrors.push(msg.text());
    }
  });

  // Ensure kill switch disabled and run a cycle to populate data
  await request.post('/api/kill-switch', { data: { enabled: false } });
  await request.post('/api/cycles/run');

  await page.goto('/');
  await expect(page.getByRole('button', { name: /run now/i })).toBeVisible();

  // 1. HEADER & GLOBAL CONTROLS
  // Refresh data button
  await page.getByRole('button', { name: 'Refresh data' }).click();

  // Agent controls
  await page.getByRole('button', { name: 'Start agent', exact: true }).click();
  await page.getByRole('button', { name: 'Pause agent', exact: true }).click();

  // Run Now button
  await page.getByRole('button', { name: /run now/i }).click();

  // 2. OVERVIEW SCREEN
  // Range buttons on portfolio chart
  for (const range of ['1D', '1W', '1M', '3M', 'ALL']) {
    const rangeBtn = page.getByRole('button', { name: range, exact: true });
    if (await rangeBtn.isVisible()) {
      await rangeBtn.click();
      await expect(rangeBtn).toHaveAttribute('aria-pressed', 'true');
    }
  }

  // Open position detail drawer
  const itcPos = page.getByRole('table').getByRole('button', { name: 'ITC ↗', exact: true });
  if (await itcPos.isVisible()) {
    await itcPos.click();
    const drawer = page.getByRole('dialog');
    await expect(drawer).toBeVisible();

    // Drawer tabs
    for (const tabName of ['OVERVIEW', 'PROPOSAL', 'FUNDAMENTALS', 'TECHNICALS', 'NEWS', 'QUANT', 'PORTFOLIO IMPACT', 'DECISION', 'SOURCES']) {
      const tab = drawer.getByRole('tab', { name: tabName, exact: true });
      if (await tab.isVisible()) {
        await tab.click();
        await expect(tab).toHaveAttribute('aria-selected', 'true');
      }
    }

    // Drawer analyze button
    const analyzeBtn = drawer.getByRole('button', { name: 'ANALYZE', exact: true });
    if (await analyzeBtn.isVisible()) {
      await analyzeBtn.click();
      await expect(drawer.getByRole('tab', { name: 'DECISION', exact: true })).toHaveAttribute('aria-selected', 'true');
    }

    // Close drawer
    await drawer.getByRole('button', { name: 'Close stock details' }).click();
    await expect(drawer).not.toBeVisible();
  }

  // Decision card expander
  const thesisExpander = page.locator('summary', { hasText: 'THESIS / SCENARIOS / RISK CHECKS' });
  if (await thesisExpander.isVisible()) {
    await thesisExpander.click();
  }

  // Activity log link to full log
  await page.getByRole('button', { name: 'FULL LOG ↗', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Activity & audit', exact: true })).toBeVisible();

  // Return to Overview
  await page.getByRole('button', { name: 'Overview', exact: true }).click();

  // Recent trades link to orders
  await page.getByRole('button', { name: 'ALL ORDERS ↗', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Orders', exact: true })).toBeVisible();

  // Return to Overview
  await page.getByRole('button', { name: 'Overview', exact: true }).click();

  // Agent cards click navigation
  await page.locator('.agent-module', { hasText: 'ANALYST' }).click();
  await expect(page.getByRole('heading', { name: 'Research desk', exact: true })).toBeVisible();

  // 3. RESEARCH DESK
  const searchBox = page.getByLabel('Search research');
  await searchBox.fill('TATA');
  await page.getByRole('button', { name: 'Clear search' }).click();
  await expect(searchBox).toHaveValue('');

  const firstItem = page.locator('.research-item').first();
  if (await firstItem.isVisible()) {
    await firstItem.click();
    for (const t of ['Fundamentals', 'Technicals', 'News', 'Quant', 'Portfolio impact', 'Final decision', 'Sources']) {
      const tab = page.getByRole('tab', { name: t, exact: true });
      if (await tab.isVisible()) {
        await tab.click();
        await expect(tab).toHaveAttribute('aria-selected', 'true');
      }
    }
  }

  // 4. PROPOSALS & ORDERS
  await page.getByRole('button', { name: 'Proposals & orders', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Proposals & orders', exact: true })).toBeVisible();
  const historyItem = page.locator('.history-item summary').first();
  if (await historyItem.isVisible()) {
    await historyItem.click();
  }

  // 5. ACTIVITY & AUDIT
  await page.getByRole('button', { name: 'Activity & audit', exact: true }).click();
  for (const filter of ['ALL', 'CYCLE', 'RISK', 'ORDERS', 'AI']) {
    await page.getByRole('tab', { name: filter, exact: true }).click();
  }
  const filterInput = page.getByLabel('Filter audit events');
  await filterInput.fill('ORDER');
  await page.getByRole('button', { name: 'Clear filter' }).click();

  // 6. ANALYTICS
  await page.getByRole('button', { name: 'Analytics', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Performance analytics', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Run backtest', exact: true }).click();
  await expect(page.locator('.backtest-chart')).toBeVisible();

  // 7. SETTINGS
  await page.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Strategy settings', exact: true })).toBeVisible();

  // Toggle universe chip
  const tataChip = page.locator('label.universe-chip', { hasText: 'TATAMOTORS' });
  await tataChip.click();
  await tataChip.click();

  // Scheduled monitoring toggle
  const scheduleToggle = page.locator('label.toggle-row', { hasText: 'Scheduled monitoring' });
  await scheduleToggle.click();
  await scheduleToggle.click();

  // Review & save button (cancel flow)
  await page.getByRole('button', { name: /^APPROVAL/ }).click();
  const saveBtn = page.getByRole('button', { name: /review & save/i });
  await expect(saveBtn).toBeEnabled();
  await saveBtn.click();
  const modal = page.getByRole('dialog', { name: /confirm strategy changes/i });
  await expect(modal).toBeVisible();
  await modal.getByRole('button', { name: 'Cancel' }).click();
  await expect(modal).not.toBeVisible();

  // 8. EMERGENCY STOP / RESUME
  await page.getByRole('button', { name: 'Overview', exact: true }).click();
  const stopBtn = page.getByRole('button', { name: /stop autonomous trading/i });
  await stopBtn.click();
  await expect(page.getByRole('button', { name: /resume orders/i })).toBeVisible();
  page.once('dialog', d => d.accept());
  await page.getByRole('button', { name: /resume orders/i }).click();
  await expect(page.getByRole('button', { name: /stop autonomous trading/i })).toBeVisible();

  expect(consoleErrors).toEqual([]);
});
