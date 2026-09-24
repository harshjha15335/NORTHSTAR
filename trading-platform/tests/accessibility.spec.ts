import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('core terminal views have no serious WCAG violations', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('button', { name: /run now/i })).toBeVisible();
  for (const name of ['Overview', 'Research', 'Proposals & orders', 'Activity & audit', 'Analytics', 'Settings']) {
    await page.getByRole('button', { name, exact: true }).click();
    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
      .analyze();
    const blocking = results.violations.filter(v => v.impact === 'critical' || v.impact === 'serious');
    expect(blocking, `${name}: ${blocking.map(v => `${v.id} (${v.nodes.length})`).join(', ')}`).toEqual([]);
  }
});
