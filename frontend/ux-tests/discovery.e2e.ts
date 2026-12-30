import { test, expect, type Page } from '@playwright/test'
import { product, groups, results, priceGaps, filterOptions } from './fixtures'

async function mockApi(page: Page) {
  await page.addInitScript(() => localStorage.setItem('age_verified', 'true'))
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    let data: unknown = []
    if (path === '/api/products/search') data = results
    else if (path === '/api/products/autocomplete') data = [{ id: 'master', name: 'Blue Dream', brand: 'Example Grower', type: 'flower' }]
    else if (path === '/api/products/filter-options') data = filterOptions
    else if (path === '/api/products/price-gaps') data = priceGaps
    else if (path.endsWith('/prices')) data = groups
    else if (path.endsWith('/pricing-history')) data = [{ date: '2026-09-22', min: 30, max: 60, avg: 45 }, { date: '2026-09-25', min: 32, max: 60, avg: 46 }]
    else if (path === '/api/products/master') data = product
    await route.fulfill({ json: data })
  })
}
test.beforeEach(async ({ page }) => { await mockApi(page) })

async function readyForScreenshot(page: Page) {
  for (const image of await page.locator('img').all()) {
    await image.scrollIntoViewIfNeeded()
    await expect(image).toHaveJSProperty('complete', true)
    expect(await image.evaluate(node => (node as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
  }
  await page.evaluate(async () => { await document.fonts.ready; window.scrollTo({ top: 0, behavior: 'instant' }) })
}

async function expectFooterNotice(page: Page) {
  const notice = page.locator('footer').getByRole('complementary', { name: 'Important site information' })
  await expect(notice).toBeVisible()
  await expect(page.getByRole('complementary', { name: 'Important site information' })).toHaveCount(1)
}

for (const width of [390, 768, 1280, 1440]) {
  test(`homepage search and layout at ${width}px`, async ({ page }, info) => {
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Find your next stop.' })).toBeVisible()
    await expect(page.getByRole('link', { name: /Browse dispensaries/ })).toHaveAttribute('href', '/dispensaries')
    await expect(page.getByRole('main')).toHaveCount(1)
    await expectFooterNotice(page)
    await expect(page.getByRole('link', { name: /Guidance/ })).toHaveCount(0)
    const board = page.getByRole('region', { name: 'Same package, different price.' })
    await expect(board.getByRole('link', { name: /Blue Dream.*3\.5g.*\$32\.00 to \$45\.00.*\$13\.00 apart/ })).toHaveAttribute('href', '/products/small')
    await expect(board.getByText(/Last checked Sep 24, 2026/)).toBeVisible()
    const search = page.getByRole('combobox', { name: 'Search products or brands' })
    await search.fill('b')
    await page.getByRole('button', { name: 'Search', exact: true }).click()
    await expect(page.getByText('Enter at least 2 characters to search.', { exact: true })).toBeVisible()
    await search.fill('blue')
    await expect(page.getByRole('option', { name: /Blue Dream/ })).toBeVisible()
    await search.press('ArrowDown')
    await search.press('Enter')
    await expect(page).toHaveURL('/products/search?q=Blue%20Dream')
    await page.goBack()
    await readyForScreenshot(page)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: info.outputPath(`home-${width}.png`), fullPage: true })
    expect(errors).toEqual([])
  })
}

for (const width of [390, 768, 1280, 1440]) {
  test(`discovery and comparison at ${width}px`, async ({ page }, info) => {
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/products/search?q=blue&max_price=70')
    await expectFooterNotice(page)
    await expect(page.getByRole('combobox', { name: 'Search products or brands' })).toHaveValue('blue')
    await expect(page.getByText('2 products found')).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await readyForScreenshot(page)
    await page.screenshot({ path: info.outputPath(`search-${width}.png`), fullPage: true })
    await page.getByRole('link', { name: 'Blue Dream', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Blue Dream', exact: true })).toBeVisible()
    await expect(page.getByText('Unknown Size Dispensary')).toHaveCount(0)
    await expect(page.getByRole('link', { name: /View at dispensary/ })).toHaveAttribute('href', 'https://example.com/product/blue-dream')
    await page.getByRole('radio', { name: '7g', exact: true }).check()
    await expect(page.getByRole('link', { name: /Visit dispensary website/ })).toHaveAttribute('href', 'https://example.com/')
    await page.getByRole('radio', { name: 'Size not reported' }).check()
    await expect(page.getByText('No dispensary link available.')).toBeVisible()
    await page.getByRole('radio', { name: '14g', exact: true }).check()
    await expect(page.getByText('No current prices for this package')).toBeVisible()
    await page.getByRole('radio', { name: '3.5g', exact: true }).check()
    await expect(page.getByText('No reviews yet.', { exact: false })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await readyForScreenshot(page)
    await page.screenshot({ path: info.outputPath(`product-${width}.png`), fullPage: true })
    await page.getByRole('link', { name: 'Back to discovery' }).first().click()
    await expect(page).toHaveURL(/q=blue&max_price=70/)
    expect(errors).toEqual([])
  })
}
test('search failure is distinct from empty results and retries preserve filters', async ({ page }) => {
  let failing = true
  await page.route('**/api/products/search?**', route => route.fulfill(failing ? { status: 503, json: { detail: 'Unavailable' } } : { json: [] }))
  await page.goto('/products/search?q=blue&min_thc=20')
  await expect(page.getByRole('heading', { name: 'We couldn’t load your results' })).toBeVisible()
  failing = false
  await page.getByRole('button', { name: 'Try again', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'No matching products' })).toBeVisible()
  await expect(page).toHaveURL(/min_thc=20/)
})
test('price failure leaves product available, with working retry', async ({ page }) => {
  let failing = true
  await page.route('**/api/products/master/prices', route => route.fulfill(failing ? { status: 503, json: {} } : { json: groups }))
  await page.goto('/products/master')
  await expectFooterNotice(page)
  await expect(page.getByRole('heading', { name: 'Blue Dream', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Retry offers' })).toBeVisible()
  failing = false
  await page.getByRole('button', { name: 'Retry offers' }).click()
  await expect(page.getByRole('radio', { name: '3.5g', exact: true })).toBeVisible()
})
test('keyboard search, package selection, mobile menu and signed-out save', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/products/search')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused()
  await page.keyboard.press('Enter')
  const input = page.getByRole('combobox', { name: 'Search products or brands' })
  await input.focus()
  await input.fill('blue')
  await expect(page.getByRole('option', { name: /Blue Dream/ })).toBeVisible()
  await input.press('ArrowDown')
  await input.press('Enter')
  await expect(page.getByText('2 products found')).toBeVisible()
  const result = page.getByRole('link', { name: 'Blue Dream', exact: true })
  await result.focus(); await page.keyboard.press('Enter')
  const first = page.getByRole('radio', { name: '3.5g', exact: true })
  await first.focus(); await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('radio', { name: '7g', exact: true })).toBeChecked()
  await page.getByRole('button', { name: 'Menu', exact: true }).click()
  await page.getByRole('navigation', { name: 'Mobile primary' }).getByRole('link', { name: 'Discover' }).focus()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Menu', exact: true })).toBeFocused()
  await page.getByRole('button', { name: 'Save product' }).click()
  await expect(page).toHaveURL(/auth\/login\?returnUrl=/)
  const returnTo = new URL(page.url()).searchParams.get('returnUrl')
  expect(returnTo).toContain('/products/master?returnTo=')
})

test('filters send supported values, validate ranges, and survive browser back', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/products/search?q=blue')
  await page.getByRole('button', { name: 'Tune the menu' }).click()
  await page.getByRole('combobox', { name: 'Product type', exact: true }).selectOption('flower')
  await page.getByRole('spinbutton', { name: 'Minimum price', exact: true }).fill('60')
  await page.getByRole('spinbutton', { name: 'Maximum price', exact: true }).fill('40')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page.getByText('Price minimum must not exceed its maximum.')).toBeVisible()
  await page.getByRole('spinbutton', { name: 'Minimum price', exact: true }).fill('20')
  await page.getByRole('spinbutton', { name: 'Minimum THC', exact: true }).fill('15')
  await page.getByRole('combobox', { name: 'Sort results' }).selectOption('price_low')
  const request = page.waitForRequest(request => request.url().includes('/api/products/search?') && request.url().includes('min_price=20'))
  await page.getByRole('button', { name: 'Apply filters' }).click()
  const params = new URL((await request).url()).searchParams
  expect(Object.fromEntries(params)).toMatchObject({ q: 'blue', product_type: 'flower', min_price: '20', max_price: '40', min_thc: '15', sort_by: 'price_low' })
  await page.goBack()
  await expect(page.getByRole('spinbutton', { name: 'Minimum price', exact: true })).toHaveValue('')
})
test('loading, missing product, optional failures and review authentication are explicit', async ({ page }) => {
  let release: () => void = () => {}
  const hold = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/products/search?**', async route => { await hold; await route.fulfill({ json: results }) })
  await page.goto('/products/search?q=blue')
  await expect(page.getByRole('heading', { name: 'Gathering prices…' })).toBeVisible()
  release()
  await expect(page.getByText('2 products found')).toBeVisible()
  await page.route('**/api/products/missing', route => route.fulfill({ status: 404, json: {} }))
  await page.goto('/products/missing')
  await expect(page.getByRole('heading', { name: 'This product could not be found' })).toBeVisible()
  await page.route('**/api/reviews/product/master?**', route => route.fulfill({ status: 503, json: {} }))
  await page.route('**/api/products/*/pricing-history?**', route => route.fulfill({ status: 503, json: {} }))
  await page.goto('/products/master')
  await expect(page.getByRole('button', { name: 'Retry reviews' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Retry price observations' })).toBeVisible()
  await page.getByRole('button', { name: 'Write a review' }).click()
  await expect(page.getByText('Please sign in to leave a review.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Submit Review' })).toHaveCount(0)
})

test('shared shell preserves one main landmark on home and legal routes', async ({ page }) => {
  for (const path of ['/', '/terms', '/privacy']) {
    await page.goto(path)
    await expect(page.getByRole('main')).toHaveCount(1)
    await expect(page.getByRole('link', { name: 'Mountain Bloom home' })).toBeVisible()
    await expectFooterNotice(page)
    await expect(page.getByRole('link', { name: /Guidance/ })).toHaveCount(0)
  }
})

test('homepage hides the price board when there is nothing to compare or it fails', async ({ page }) => {
  for (const response of [{ json: [] }, { status: 503, json: {} }]) {
    await page.route('**/api/products/price-gaps', route => route.fulfill(response))
    const answered = page.waitForResponse('**/api/products/price-gaps')
    await page.goto('/')
    await answered
    await expect(page.getByRole('heading', { name: 'Same package, different price.' })).toHaveCount(0)
    await expect(page.getByRole('heading', { name: 'A little clarity before you go.' })).toBeVisible()
  }
})
test('vape filter uses the stored type, also from older links', async ({ page }) => {
  const request = page.waitForRequest(request => request.url().includes('/api/products/search?'))
  await page.goto('/products/search?q=blue&product_type=vaporizer')
  expect(new URL((await request).url()).searchParams.get('product_type')).toBe('vape')
  await expect(page.getByRole('combobox', { name: 'Product type', exact: true })).toHaveValue('vape')
})
test('browses by dispensary, brand and size without a search, sorted by price per gram', async ({ page }) => {
  await page.goto('/products/search')
  await expect(page.getByRole('heading', { name: 'What are you looking for?' })).toBeVisible()
  await page.getByRole('combobox', { name: 'Dispensary', exact: true }).selectOption('Other Dispensary')
  await page.getByRole('combobox', { name: 'Brand', exact: true }).selectOption('Second Grower')
  await page.getByRole('combobox', { name: 'Package size' }).selectOption('28g (1 oz)')
  await page.getByRole('combobox', { name: 'Sort results' }).selectOption('Price per gram: low to high')
  const request = page.waitForRequest(request => request.url().includes('/api/products/search?'))
  await page.getByRole('button', { name: 'Apply filters' }).click()
  expect(Object.fromEntries(new URL((await request).url()).searchParams)).toEqual({ dispensary_id: 'other', brand: 'Second Grower', size: '28', sort_by: 'price_per_gram' })
  await expect(page.getByText('3 active filters')).toBeVisible()
  await expect(page.getByText('$7.14 per gram for 7g')).toBeVisible()
  await page.reload()
  await expect(page.getByRole('combobox', { name: 'Dispensary', exact: true })).toHaveValue('other')
})
test('shows more results until all are listed', async ({ page }) => {
  const many = Array.from({ length: 60 }, (_, index) => ({ ...results[0], id: `p${index}`, name: `Strain ${index}` }))
  await page.route('**/api/products/search?**', route => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset') ?? 0)
    return route.fulfill({ json: many.slice(offset, offset + 50), headers: { 'X-Total-Count': '60', 'Access-Control-Allow-Origin': '*', 'Access-Control-Expose-Headers': 'X-Total-Count' } })
  })
  await page.goto('/products/search?product_type=flower')
  await expect(page.getByText('60 products found · Showing 50')).toBeVisible()
  await page.getByRole('button', { name: 'Show more' }).click()
  await expect(page.getByText('60 products found', { exact: true })).toBeVisible()
  await expect(page.getByTestId('product-card')).toHaveCount(60)
  await expect(page.getByRole('button', { name: 'Show more' })).toHaveCount(0)
})
test('showing more ends when a product is added in the meantime', async ({ page }) => {
  const many = Array.from({ length: 120 }, (_, index) => ({ ...results[0], id: `p${index}`, name: `Strain ${index}` }))
  const offsets: number[] = []
  await page.route('**/api/products/search?**', route => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset') ?? 0)
    offsets.push(offset)
    const menu = offset ? [{ ...results[0], id: 'new', name: 'New strain' }, ...many] : many
    return route.fulfill({ json: menu.slice(offset, offset + 50), headers: { 'X-Total-Count': String(menu.length), 'Access-Control-Allow-Origin': '*', 'Access-Control-Expose-Headers': 'X-Total-Count' } })
  })
  await page.goto('/products/search?product_type=flower')
  await page.getByRole('button', { name: 'Show more' }).click()
  await expect(page.getByText('121 products found · Showing 99')).toBeVisible()
  await page.getByRole('button', { name: 'Show more' }).click()
  await expect(page.getByText('120 products found', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Show more' })).toHaveCount(0)
  expect(offsets.filter(Boolean)).toEqual([50, 100])
})
test('example searches start a search', async ({ page }) => {
  await page.goto('/products/search')
  await page.getByRole('navigation', { name: 'Example searches' }).getByRole('link', { name: 'gummies' }).click()
  await expect(page).toHaveURL('/products/search?q=gummies')
  await expect(page.getByText('2 products found')).toBeVisible()
})
