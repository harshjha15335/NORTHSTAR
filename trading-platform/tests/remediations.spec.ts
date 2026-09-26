import { expect, test } from '@playwright/test';

test.describe('Audit Remediations & Interactive Verifications', () => {
  test('deep-linking and browser back/forward history navigation', async ({ page }) => {
    // 1. Direct load with deep-link hash
    await page.goto('/#analytics');
    await expect(page.getByRole('heading', { name: 'Performance analytics', exact: true })).toBeVisible();

    // 2. Navigate via UI to research
    await page.getByRole('button', { name: 'Research', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Research desk', exact: true })).toBeVisible();
    expect(page.url()).toContain('#research');

    // 3. Navigate via UI to settings
    await page.getByRole('button', { name: 'Settings', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Strategy settings', exact: true })).toBeVisible();
    expect(page.url()).toContain('#settings');

    // 4. Test browser Back button
    await page.goBack();
    await expect(page.getByRole('heading', { name: 'Research desk', exact: true })).toBeVisible();

    // 5. Test browser Forward button
    await page.goForward();
    await expect(page.getByRole('heading', { name: 'Strategy settings', exact: true })).toBeVisible();

    // 6. Test browser refresh retains the view
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Strategy settings', exact: true })).toBeVisible();
  });

  test('backtest execution renders equity curve trajectory and metrics', async ({ page }) => {
    await page.goto('/#analytics');
    await expect(page.getByRole('heading', { name: 'Performance analytics', exact: true })).toBeVisible();

    const runBtn = page.getByRole('button', { name: 'Run backtest', exact: true });
    await expect(runBtn).toBeVisible();
    await runBtn.click();

    // Verify results container and synthetic history label
    await expect(page.getByText('SYNTHETIC HISTORY · COMPUTED BY PYTHON', { exact: true })).toBeVisible();

    // Verify equity curve SVG rendered
    const chart = page.locator('.backtest-chart');
    await expect(chart).toBeVisible();
    await expect(chart.locator('svg')).toBeVisible();
    await expect(chart).toContainText('SIMULATED STRATEGY TRAJECTORY');
  });

  test('research desk search filtering, clear filter, and informative empty state', async ({ page, request }) => {
    // Run an initial cycle to populate research if empty
    await request.post('/api/cycles/run');
    await page.goto('/#research');
    await expect(page.getByRole('heading', { name: 'Research desk', exact: true })).toBeVisible();

    const searchInput = page.getByLabel('Search research');
    await expect(searchInput).toBeVisible();

    // Search for a non-existent symbol
    await searchInput.fill('NONEXISTENT');
    await expect(page.getByText('No results for "NONEXISTENT"', { exact: false })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Clear filter' })).toBeVisible();

    // Click clear filter button
    await page.getByRole('button', { name: 'Clear filter' }).click();
    await expect(searchInput).toHaveValue('');
    await expect(page.locator('.research-item').first()).toBeVisible();
  });

  test('activity log filtering tabs and search', async ({ page, request }) => {
    await request.post('/api/cycles/run');
    await page.goto('/#activity');
    await expect(page.getByRole('heading', { name: 'Activity & audit', exact: true })).toBeVisible();

    // Test filter tabs
    for (const tab of ['CYCLE', 'ORDERS', 'AI', 'ALL']) {
      const tabBtn = page.getByRole('tab', { name: tab, exact: true });
      await tabBtn.click();
      await expect(tabBtn).toHaveAttribute('aria-selected', 'true');
    }

    // Test filter search input
    const filterInput = page.getByLabel('Filter audit events');
    await filterInput.fill('SCAN');
    await expect(page.locator('.audit-event').first()).toBeVisible();

    // Clear filter
    await page.getByRole('button', { name: 'Clear filter', exact: true }).click();
    await expect(filterInput).toHaveValue('');
  });

  test('recent trades ALL ORDERS navigation and clickable agent modules', async ({ page, request }) => {
    await request.post('/api/cycles/run');
    await page.goto('/');

    // 1. ALL ORDERS button in recent trades
    const allOrdersBtn = page.getByRole('button', { name: 'ALL ORDERS ↗' });
    await expect(allOrdersBtn).toBeVisible();
    await allOrdersBtn.click();
    await expect(page.getByRole('heading', { name: 'Orders', exact: true })).toBeVisible();
    expect(page.url()).toContain('#orders');

    // 2. Return to overview
    await page.getByRole('button', { name: 'Overview', exact: true }).click();

    // 3. Click GUARD agent module -> navigates to orders
    const guardModule = page.locator('.agent-module', { hasText: 'GUARD' });
    await guardModule.click();
    await expect(page.getByRole('heading', { name: 'Orders', exact: true })).toBeVisible();

    // 4. Return to overview and click QUANT agent module -> navigates to analytics
    await page.getByRole('button', { name: 'Overview', exact: true }).click();
    const quantModule = page.locator('.agent-module', { hasText: 'QUANT' });
    await quantModule.click();
    await expect(page.getByRole('heading', { name: 'Performance analytics', exact: true })).toBeVisible();
  });
});
