import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

const blockingAxe = async (page: Page) => (await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze())
  .violations.filter(item => item.impact === 'critical' || item.impact === 'serious')

test.beforeEach(async ({ request }) => { await request.post('/api/kill-switch', { data: { enabled: false } }) })

test('runtime control census recursively includes conditional states', async ({ page, request }, testInfo) => {
  await request.post('/api/cycles/run')
  const inventory = new Set<string>()
  const collect = async (state: string) => {
    const controls = await page.locator('button,a[href],input,textarea,select,summary,[role=button],[role=tab],[role=menuitem],[role=switch],[role=checkbox],[role=slider],[tabindex]').evaluateAll((nodes, label) => nodes.map(node => {
      const element = node as HTMLElement
      const name = element.getAttribute('aria-label') || element.innerText?.replace(/\s+/g, ' ').trim() || element.getAttribute('name') || element.getAttribute('type') || ''
      return `${label}|${element.tagName.toLowerCase()}|${element.getAttribute('role') || ''}|${name.slice(0, 100)}`
    }), state)
    controls.forEach(item => inventory.add(item))
  }
  await page.goto('/#overview'); await collect('overview')
  const stock = page.locator('.position-symbol').first()
  if (await stock.isVisible()) { await stock.click(); await collect('drawer'); await page.keyboard.press('Escape') }
  for (const route of ['research', 'orders', 'activity', 'analytics', 'settings']) {
    await page.goto(`/#${route}`); await collect(route)
  }
  await page.getByRole('button', { name: /^APPROVAL/ }).click()
  await page.getByRole('button', { name: /review & save/i }).click(); await collect('settings-modal')
  const report = JSON.stringify({ count: inventory.size, controls: [...inventory].sort() }, null, 2)
  await testInfo.attach('runtime-control-inventory.json', { body: report, contentType: 'application/json' })
  console.log(`RUNTIME_CONTROL_COUNT=${inventory.size}`)
  expect(inventory.size).toBeGreaterThan(39)
})

test('deterministic 240-action navigation chaos stays responsive and error free', async ({ page }) => {
  const errors: string[] = [], failures: string[] = []
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
  page.on('requestfailed', request => failures.push(`${request.method()} ${request.url()}`))
  await page.goto('/')
  const routes = ['Overview', 'Research', 'Proposals & orders', 'Activity & audit', 'Analytics', 'Settings']
  let seed = 0x51a7
  for (let index = 0; index < 240; index++) {
    seed = (seed * 1664525 + 1013904223) >>> 0
    const name = routes[seed % routes.length]
    await page.getByRole('button', { name, exact: true }).click()
    if (index % 12 === 0) {
      await expect(page.locator('.terminal-shell')).toBeVisible()
      await expect(page.locator('body')).not.toBeEmpty()
    }
  }
  expect(errors).toEqual([])
  expect(failures).toEqual([])
})

test('network faults recover without permanent loading or blank screen', async ({ page }) => {
  let outage = true
  await page.route('**/api/dashboard', async route => {
    if (outage) await route.fulfill({ status: 503, contentType: 'application/json', body: '{"detail":"temporary outage"}' })
    else await route.continue()
  })
  await page.goto('/')
  await expect(page.getByRole('status')).toContainText(/provider offline/i)
  outage = false
  await expect(page.getByRole('button', { name: /run now/i })).toBeVisible({ timeout: 8_000 })
  await expect(page.getByText(/provider offline/i)).not.toBeVisible({ timeout: 8_000 })

  await page.route('**/api/backtests/run', route => route.fulfill({ status: 429, contentType: 'application/json', body: '{"detail":"rate limited"}' }))
  await page.getByRole('button', { name: 'Analytics', exact: true }).click()
  await page.getByRole('button', { name: 'Run backtest', exact: true }).click()
  await expect(page.getByText('rate limited', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Run backtest', exact: true })).toBeEnabled()
})

test('keyboard-only modal and stock drawer trap focus, escape, and restore focus', async ({ page, request }) => {
  await request.post('/api/cycles/run')
  await page.goto('/#settings')
  const approval = page.getByRole('button', { name: /^APPROVAL/ })
  await approval.focus(); await page.keyboard.press('Enter')
  const save = page.getByRole('button', { name: /review & save/i })
  await save.focus(); await page.keyboard.press('Enter')
  const modal = page.getByRole('dialog', { name: /confirm strategy changes/i })
  await expect(modal).toBeVisible()
  await expect(modal.getByRole('button', { name: 'Cancel' })).toBeFocused()
  await page.keyboard.press('Shift+Tab')
  await expect(modal.getByRole('button', { name: 'Confirm changes' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(modal).not.toBeVisible()
  await expect(save).toBeFocused()

  await page.getByRole('button', { name: 'Overview', exact: true }).click()
  const symbol = page.locator('.position-symbol').first()
  if (await symbol.isVisible()) {
    await symbol.focus(); await page.keyboard.press('Enter')
    const drawer = page.getByRole('dialog')
    await expect(drawer.getByRole('button', { name: 'Close stock details' })).toBeFocused()
    await page.keyboard.press('Escape')
    await expect(drawer).not.toBeVisible()
    await expect(symbol).toBeFocused()
  }
})

test('responsive and axe matrix covers settings modal at every viewport width', async ({ page, request }) => {
  await request.post('/api/cycles/run')
  const widths = [320, 375, 390, 768, 1024, 1280, 1440, 1920, 2560]
  for (const width of widths) {
    await page.setViewportSize({ width, height: width === 320 ? 568 : 900 })
    await page.goto('/#settings')
    await expect(page.getByRole('heading', { name: 'Strategy settings' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), `overflow at ${width}`).toBe(true)
    await page.getByRole('button', { name: /^APPROVAL/ }).click()
    await page.getByRole('button', { name: /review & save/i }).click()
    expect(await blockingAxe(page), `settings modal at ${width}`).toEqual([])
    await page.keyboard.press('Escape')
  }
})

test('axe matrix covers routes, empty research state, and stock drawer', async ({ page, request }) => {
  await request.post('/api/cycles/run')
  for (const route of ['overview', 'research', 'orders', 'activity', 'analytics', 'settings']) {
    await page.goto(`/#${route}`)
    expect(await blockingAxe(page), route).toEqual([])
  }
  await page.goto('/#research')
  await page.getByLabel('Search research').fill('NO_MATCH_EXPECTED')
  expect(await blockingAxe(page), 'empty research state').toEqual([])
  await page.getByRole('button', { name: 'Overview', exact: true }).click()
  const stock = page.locator('.position-symbol').first()
  if (await stock.isVisible()) { await stock.click(); expect(await blockingAxe(page), 'drawer').toEqual([]) }
})

test('refresh and history torture does not retain stale drawers or routes', async ({ page, request }) => {
  await request.post('/api/cycles/run')
  await page.goto('/#overview')
  const stock = page.locator('.position-symbol').first()
  if (await stock.isVisible()) { await stock.click(); await page.reload(); await expect(page.getByRole('dialog')).not.toBeVisible() }
  for (const route of ['research', 'settings', 'analytics', 'activity', 'orders']) await page.goto(`/#${route}`)
  await page.goBack(); await page.goBack(); await page.goForward(); await page.goForward(); await page.goBack(); await page.reload()
  await expect(page.locator('.terminal-shell')).toBeVisible()
  expect(page.url()).toContain('#activity')
})
