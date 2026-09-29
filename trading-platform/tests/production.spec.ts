import { expect, test } from '@playwright/test'

test('built bundle serves every route and talks to the API', async ({ page }) => {
  const errors: string[] = []
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
  await page.goto('/#overview')
  await expect(page.getByRole('button', { name: /run now/i })).toBeVisible()
  for (const [hash, heading] of [
    ['research', 'Research desk'], ['orders', 'Orders'], ['activity', 'Activity & audit'],
    ['analytics', 'Performance analytics'], ['settings', 'Strategy settings'],
  ] as const) {
    await page.goto(`/#${hash}`)
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
  }
  expect(errors).toEqual([])
})
