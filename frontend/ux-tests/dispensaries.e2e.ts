import { expect, test, type Page } from '@playwright/test'
import type { DispensaryDetail, DispensarySummary, InventoryItem } from '../lib/dispensary-contracts'

const directory: DispensarySummary[] = [{
  id: 'shop',
  name: 'Example Dispensary',
  location: 'Salt Lake City, UT',
  hours: '9am–8pm',
  website: 'https://example.com',
  product_count: 2,
  active_promotions: 1,
  created_at: null,
}]

const detail: DispensaryDetail = {
  ...directory[0],
  promotions: [{
    id: 'promo',
    title: 'Friday special',
    description: 'Selected products only.',
    discount_percentage: 10,
    discount_amount: null,
    recurring_pattern: 'friday',
    start_date: '2026-09-01T00:00:00Z',
    end_date: null,
  }],
}

const inventory: InventoryItem[] = [{
  product_id: 'master',
  variant_id: 'small',
  product_name: 'Blue Dream',
  brand: 'Example Grower',
  product_type: 'flower',
  thc_percentage: 22.5,
  cbd_percentage: null,
  weight: '3.5g',
  weight_grams: 3.5,
  price: 32,
  in_stock: true,
  last_updated: '2026-09-25T09:00:00Z',
}]

interface FixtureOptions {
  directory?: DispensarySummary[]
  detail?: DispensaryDetail
  inventory?: InventoryItem[]
}

async function mockDispensaries(page: Page, options: FixtureOptions = {}) {
  const directoryResponse = options.directory ?? directory
  const detailResponse = options.detail ?? detail
  const inventoryResponse = options.inventory ?? inventory

  await page.addInitScript(() => localStorage.setItem('age_verified', 'true'))
  await page.route('**/api/**', (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === '/api/dispensaries') return route.fulfill({ json: directoryResponse })
    if (path === '/api/dispensaries/shop') return route.fulfill({ json: detailResponse })
    if (path === '/api/dispensaries/shop/inventory') return route.fulfill({ json: inventoryResponse })
    return route.fulfill({ json: [] })
  })
}

for (const width of [390, 768, 1280, 1440]) {
  test(`dispensary journey at ${width}px`, async ({ page }, testInfo) => {
    const browserErrors: string[] = []
    page.on('console', (message) => {
      if (message.type() === 'error') browserErrors.push(message.text())
    })
    page.on('pageerror', (error) => browserErrors.push(error.message))

    await mockDispensaries(page)
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/dispensaries')
    await expect(page.getByRole('heading', { name: 'Dispensaries', exact: true })).toBeVisible()
    await expect(page.locator('footer').getByRole('complementary', { name: 'Important site information' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Explore inventory' })).toBeVisible()
    await expect(page.getByRole('link', { name: /Visit website/ })).toHaveAttribute('target', '_blank')
    await expect(page.getByText(/Purchases happen there, not on Mountain Bloom/)).toBeVisible()
    await page.evaluate(async () => {
      await document.fonts.ready
      await Promise.all(Array.from(document.images).map((image) => image.complete
        ? Promise.resolve()
        : new Promise<void>((resolve) => image.addEventListener('load', () => resolve(), { once: true }))))
    })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`dispensaries-${width}.png`), fullPage: true })

    await page.getByRole('link', { name: 'Explore inventory' }).click()
    await expect(page.getByRole('heading', { name: 'Example Dispensary' })).toBeVisible()
    await expect(page.locator('footer').getByRole('complementary', { name: 'Important site information' })).toBeVisible()
    await expect(page.getByText('Current dispensary offer')).toBeVisible()
    await expect(page.getByRole('link', { name: 'Blue Dream' })).toHaveAttribute('href', /returnTo=/)
    await expect(page.getByRole('link', { name: /Visit dispensary website/ })).toHaveAttribute('target', '_blank')
    await expect(page.getByText(/Purchases happen there, not on Mountain Bloom/)).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`dispensary-detail-${width}.png`), fullPage: true })
    expect(browserErrors).toEqual([])
  })
}

test('directory failure and empty responses remain explicit and recoverable', async ({ page }) => {
  await mockDispensaries(page)
  let calls = 0
  await page.route('**/api/dispensaries', (route) => {
    calls += 1
    return calls === 1
      ? route.fulfill({ status: 503, json: {} })
      : route.fulfill({ json: [] })
  })

  await page.goto('/dispensaries')
  await expect(page.getByRole('heading', { name: 'Dispensaries could not be loaded' })).toBeVisible()
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { name: 'No dispensaries are available right now' })).toBeVisible()
  await expect(page.getByText(/do not substitute sample locations/i)).toBeVisible()
})

test('missing fields and unsafe external destinations stay explicit', async ({ page }) => {
  const incompleteDirectory = [{ ...directory[0], location: null, hours: null, website: 'javascript:alert(1)', active_promotions: 0 }]
  const incompleteDetail = { ...detail, location: null, hours: null, website: 'javascript:alert(1)', promotions: [] }
  const incompleteInventory = [{ ...inventory[0], brand: null, thc_percentage: null, weight: null, last_updated: null }]
  await mockDispensaries(page, {
    directory: incompleteDirectory,
    detail: incompleteDetail,
    inventory: incompleteInventory,
  })

  await page.goto('/dispensaries')
  await expect(page.getByText('Location not reported')).toBeVisible()
  await expect(page.getByText('Hours not reported')).toBeVisible()
  await expect(page.getByRole('link', { name: /Visit website/ })).toHaveCount(0)
  await page.getByRole('link', { name: 'Explore inventory' }).click()
  await expect(page.getByText('No active offers are reported right now.')).toBeVisible()
  await expect(page.getByText('THC not reported')).toBeVisible()
  await expect(page.getByText(/Size not reported/)).toBeVisible()
  await expect(page.getByText(/Last checked date not reported/)).toBeVisible()
  await expect(page.getByRole('link', { name: /Visit dispensary website/ })).toHaveCount(0)
})

test('detail not-found and transient failures have distinct recovery paths', async ({ page }) => {
  await mockDispensaries(page)
  await page.route('**/api/dispensaries/missing', (route) => route.fulfill({ status: 404, json: { detail: 'Not found' } }))
  await page.goto('/dispensaries/missing')
  await expect(page.getByRole('heading', { name: 'This dispensary could not be found' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Browse dispensaries' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Try again' })).toHaveCount(0)

  let detailCalls = 0
  await page.route('**/api/dispensaries/shop', (route) => {
    detailCalls += 1
    return detailCalls === 1
      ? route.fulfill({ status: 503, json: {} })
      : route.fulfill({ json: detail })
  })
  await page.goto('/dispensaries/shop')
  await expect(page.getByRole('heading', { name: 'Dispensary details could not be loaded' })).toBeVisible()
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { name: 'Example Dispensary' })).toBeVisible()
})

test('inventory errors recover without hiding dispensary details', async ({ page }) => {
  await mockDispensaries(page)
  let inventoryCalls = 0
  await page.route('**/api/dispensaries/shop/inventory**', (route) => {
    inventoryCalls += 1
    return inventoryCalls === 1
      ? route.fulfill({ status: 503, json: {} })
      : route.fulfill({ json: inventory })
  })

  await page.goto('/dispensaries/shop')
  await expect(page.getByRole('heading', { name: 'Example Dispensary' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Inventory could not be loaded' })).toBeVisible()
  await page.getByRole('button', { name: 'Retry inventory' }).click()
  await expect(page.getByRole('link', { name: 'Blue Dream' })).toBeVisible()
})

test('inventory controls use supported API filters and sort values', async ({ page }) => {
  await mockDispensaries(page)
  await page.goto('/dispensaries/shop')
  await expect(page.getByRole('link', { name: 'Blue Dream' })).toBeVisible()

  const flowerRequest = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return url.pathname.endsWith('/inventory') && url.searchParams.get('product_type') === 'flower'
  })
  await page.getByRole('button', { name: 'Flower' }).click()
  await flowerRequest
  await expect(page.getByRole('button', { name: 'Flower' })).toHaveAttribute('aria-pressed', 'true')

  const sortedRequest = page.waitForRequest((request) => {
    const url = new URL(request.url())
    return url.pathname.endsWith('/inventory')
      && url.searchParams.get('product_type') === 'flower'
      && url.searchParams.get('sort_by') === 'price_low'
  })
  await page.getByLabel('Sort inventory').selectOption('price_low')
  await sortedRequest
  await expect(page.getByRole('link', { name: 'Blue Dream' })).toBeVisible()
})

test('the primary directory action is keyboard operable', async ({ page }) => {
  await mockDispensaries(page)
  await page.goto('/dispensaries')
  const explore = page.getByRole('link', { name: 'Explore inventory' })
  await explore.focus()
  await expect(explore).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/dispensaries\/shop$/)
  await expect(page.getByRole('heading', { name: 'Example Dispensary' })).toBeVisible()
})
