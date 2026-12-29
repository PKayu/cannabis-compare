const FALLBACK_RETURN_URL = '/'
const LOCAL_ORIGIN = 'https://mountain-bloom.local'

/**
 * Keep authentication returns on this application. URL parsing also catches
 * backslash variants that browsers normalize into protocol-relative URLs.
 */
export function sanitizeReturnUrl(raw: string | null | undefined): string {
  if (!raw || !raw.startsWith('/')) return FALLBACK_RETURN_URL

  try {
    const parsed = new URL(raw, LOCAL_ORIGIN)
    if (parsed.origin !== LOCAL_ORIGIN) return FALLBACK_RETURN_URL
    return `${parsed.pathname}${parsed.search}${parsed.hash}`
  } catch {
    return FALLBACK_RETURN_URL
  }
}

export function loginUrlFor(returnUrl: string): string {
  return `/auth/login?returnUrl=${encodeURIComponent(sanitizeReturnUrl(returnUrl))}`
}
