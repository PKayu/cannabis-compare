import { loginUrlFor, sanitizeReturnUrl } from '../auth-return'

describe('authentication return paths', () => {
  it('keeps same-origin relative paths with query and hash state', () => {
    expect(sanitizeReturnUrl('/products/blue?returnTo=%2Fproducts%2Fsearch#compare')).toBe(
      '/products/blue?returnTo=%2Fproducts%2Fsearch#compare',
    )
  })

  it.each([
    ['https://example.com'],
    ['//example.com'],
    ['/\\example.com'],
    ['not-a-path'],
    [null],
  ])('rejects an unsafe or missing return value: %s', (value) => {
    expect(sanitizeReturnUrl(value)).toBe('/')
  })

  it('creates an encoded login URL from a safe return path', () => {
    expect(loginUrlFor('/watchlist?from=nav')).toBe('/auth/login?returnUrl=%2Fwatchlist%3Ffrom%3Dnav')
  })
})
