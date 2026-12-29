import { expect, test, type Page } from '@playwright/test'
import { loadEnvConfig } from '@next/env'

loadEnvConfig(process.cwd())

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL
const projectRef = supabaseUrl ? new URL(supabaseUrl).hostname.split('.')[0] : ''
const authStorageKey = projectRef ? `sb-${projectRef}-auth-token` : ''

const savedProducts = [
  {
    id: 'watch-1',
    product_id: 'blue-dream',
    product_name: 'Blue Dream',
    product_type: 'flower',
    alert_on_stock: true,
    alert_on_price_drop: true,
    price_drop_threshold: 10,
    created_at: '2026-09-25T09:00:00Z',
  },
  {
    id: 'watch-2',
    product_id: 'calm-tincture',
    product_name: 'Calm Tincture With An Extraordinarily Long Product Name',
    product_type: 'tincture',
    alert_on_stock: false,
    alert_on_price_drop: false,
    price_drop_threshold: null,
    created_at: '2026-09-24T09:00:00Z',
  },
]

function encodeJwtPart(value: unknown) {
  return Buffer.from(JSON.stringify(value)).toString('base64url')
}

function testSession() {
  const now = Math.floor(Date.now() / 1000)
  const accessToken = `${encodeJwtPart({ alg: 'HS256', typ: 'JWT' })}.${encodeJwtPart({
    sub: 'patient-1',
    aud: 'authenticated',
    role: 'authenticated',
    email: 'patient@example.com',
    exp: now + 3600,
  })}.test-signature`
  const timestamp = new Date().toISOString()

  return {
    access_token: accessToken,
    refresh_token: 'test-refresh-token',
    expires_in: 3600,
    expires_at: now + 3600,
    token_type: 'bearer',
    user: {
      id: 'patient-1',
      aud: 'authenticated',
      role: 'authenticated',
      email: 'patient@example.com',
      email_confirmed_at: timestamp,
      confirmed_at: timestamp,
      last_sign_in_at: timestamp,
      app_metadata: { provider: 'email', providers: ['email'] },
      user_metadata: {},
      identities: [],
      created_at: timestamp,
      updated_at: timestamp,
    },
  }
}

async function preparePage(page: Page, authenticated = false) {
  await page.addInitScript(({ key, session }) => {
    window.localStorage.setItem('age_verified', 'true')
    if (key && session) window.localStorage.setItem(key, JSON.stringify(session))
  }, { key: authenticated ? authStorageKey : '', session: authenticated ? testSession() : null })
}

async function mockWatchlist(page: Page, response = savedProducts) {
  await page.route('**/api/watchlist/**', (route) => {
    if (route.request().method() === 'PATCH') {
      return route.fulfill({ json: { status: 'updated', product_id: 'blue-dream' } })
    }
    if (route.request().method() === 'DELETE') {
      return route.fulfill({ json: { status: 'removed', product_id: 'blue-dream' } })
    }
    return route.fulfill({ json: response })
  })
}

for (const width of [390, 768, 1280, 1440]) {
  test(`account entry and saved products at ${width}px`, async ({ page }, testInfo) => {
    const browserErrors: string[] = []
    page.on('console', (message) => {
      if (message.type() === 'error') browserErrors.push(`${message.text()} ${message.location().url}`.trim())
    })
    page.on('pageerror', (error) => browserErrors.push(error.message))
    page.on('response', (response) => {
      if (response.status() >= 400) browserErrors.push(`${response.status()} ${response.url()}`)
    })

    await preparePage(page)
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/auth/login?returnUrl=%2Fwatchlist')
    await expect(page.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible()
    await expect(page.getByText(/return to the page where you started/i)).toBeVisible()
    await expect(page.getByLabel('Email address')).toBeVisible()
    await expect(page.locator('footer').getByRole('complementary', { name: 'Important site information' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`sign-in-${width}.png`), fullPage: true })

    // Leaving while links are still prefetching logs a console error for the cancelled request
    await page.waitForLoadState('networkidle')
    await page.context().clearCookies()
    await page.evaluate(({ key, session }) => localStorage.setItem(key, JSON.stringify(session)), {
      key: authStorageKey,
      session: testSession(),
    })
    await mockWatchlist(page)
    await page.goto('/watchlist')
    await expect(page.getByRole('heading', { name: 'Saved products', exact: true })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Blue Dream' })).toBeVisible()
    await expect(page.getByText(/Extraordinarily Long Product Name/)).toBeVisible()
    await expect(page.getByLabel('Notify me after a price drop of')).toHaveValue('10')
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`saved-products-${width}.png`), fullPage: true })
    expect(browserErrors).toEqual([])
  })
}

test('signed-out protected route keeps the return destination', async ({ page }) => {
  await preparePage(page)
  await page.goto('/watchlist')
  await expect(page).toHaveURL(/\/auth\/login\?returnUrl=%2Fwatchlist$/)
  await expect(page.getByText(/return to the page where you started/i)).toBeVisible()
})

test('saved-product settings update in place and removal asks for confirmation', async ({ page }) => {
  await preparePage(page, true)
  await mockWatchlist(page)
  await page.goto('/watchlist')
  await expect(page.getByRole('link', { name: 'Blue Dream' })).toBeVisible()

  const update = page.waitForRequest((request) => request.method() === 'PATCH' && request.url().endsWith('/api/watchlist/blue-dream'))
  await page.getByLabel('Notify me after a price drop of').selectOption('20')
  expect((await update).postDataJSON()).toEqual({ price_drop_threshold: 20 })

  await page.getByRole('button', { name: 'Remove from saved products' }).first().click()
  await expect(page.getByRole('group', { name: 'Remove Blue Dream' })).toBeVisible()
  await page.getByRole('button', { name: 'Keep it' }).click()
  await expect(page.getByRole('link', { name: 'Blue Dream' })).toBeVisible()
})

test('watchlist failures and empty state remain distinct and recoverable', async ({ page }) => {
  await preparePage(page, true)
  let requests = 0
  await page.route('**/api/watchlist/**', (route) => {
    requests += 1
    return requests <= 2
      ? route.fulfill({ status: 503, json: {} })
      : route.fulfill({ json: [] })
  })
  await page.goto('/watchlist')
  await expect(page.getByRole('heading', { name: 'Saved products could not be loaded' })).toBeVisible()
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { name: 'Your saved list is ready for a first product' })).toBeVisible()
})

test('callback failure keeps a safe retry and rejects an external return', async ({ page }) => {
  await preparePage(page)
  await page.goto('/auth/callback?returnUrl=%2Fwatchlist')
  await expect(page.getByRole('heading', { name: /try that again/i })).toBeVisible({ timeout: 5000 })
  await expect(page.getByRole('link', { name: 'Try signing in again' })).toHaveAttribute('href', '/auth/login?returnUrl=%2Fwatchlist')

  await page.goto('/auth/callback?returnUrl=https%3A%2F%2Fexample.com')
  await expect(page.getByRole('heading', { name: /try that again/i })).toBeVisible({ timeout: 5000 })
  await expect(page.getByRole('link', { name: 'Try signing in again' })).toHaveAttribute('href', '/auth/login?returnUrl=%2F')
})
