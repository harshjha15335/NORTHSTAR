import { expect, test } from '@playwright/test';

test('terminal desktop visual baseline', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('button', { name: /run now/i })).toBeVisible();
  await page.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Strategy settings' })).toBeVisible();
  await expect(page).toHaveScreenshot('terminal-desktop.png', {
    fullPage: true,
    mask: [page.locator('.terminal-header-meta'), page.locator('.terminal-log time'), page.locator('.terminal-chart-current span'), page.locator('.terminal-chart-dates')],
  });
});

test('terminal mobile visual baseline has no horizontal overflow', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.getByRole('button', { name: /run now/i })).toBeVisible();
  await page.getByRole('button', { name: 'Settings', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Strategy settings' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
  await expect(page).toHaveScreenshot('terminal-mobile.png', {
    fullPage: true,
    mask: [page.locator('.terminal-header-meta'), page.locator('.terminal-log time'), page.locator('.terminal-chart-current span'), page.locator('.terminal-chart-dates')],
  });
});
