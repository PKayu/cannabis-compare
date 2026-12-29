// Kept in localStorage because a magic link usually opens in a new tab, which
// cannot see the original tab's sessionStorage.
const KEY = 'mountain-bloom:pending-auth-action'
const MAX_AGE_MS = 30 * 60 * 1000
const MAX_FUTURE_SKEW_MS = 60 * 1000

export interface PendingSaveAction {
  type: 'save-product'
  productId: string
  returnUrl: string
  threshold: number
  createdAt: number
}

export function storePendingSave(productId: string, returnUrl: string, threshold: number) {
  if (
    typeof window === 'undefined'
    || !productId
    || !returnUrl.startsWith('/')
    || returnUrl.startsWith('//')
    || returnUrl.startsWith('/\\')
    || !Number.isFinite(threshold)
    || threshold < 1
    || threshold > 100
  ) return
  const action: PendingSaveAction = { type: 'save-product', productId, returnUrl, threshold, createdAt: Date.now() }
  try {
    window.localStorage.setItem(KEY, JSON.stringify(action))
  } catch {
    // A disabled or full store should not block the sign-in journey.
  }
}

export function takePendingSave(productId: string, currentUrl?: string): PendingSaveAction | null {
  if (typeof window === 'undefined') return null
  let raw: string | null = null
  try {
    raw = window.localStorage.getItem(KEY)
  } catch {
    return null
  }
  if (!raw) return null
  try {
    const action = JSON.parse(raw) as PendingSaveAction
    const age = Date.now() - action.createdAt
    // Another tab showing a different product must not use up a save that is still waiting
    const waitingForOtherProduct = action.productId !== productId && age <= MAX_AGE_MS
    if (!waitingForOtherProduct) window.localStorage.removeItem(KEY)
    if (
      action.type !== 'save-product'
      || action.productId !== productId
      || age > MAX_AGE_MS
      || age < -MAX_FUTURE_SKEW_MS
      || !Number.isFinite(action.threshold)
      || action.threshold < 1
      || action.threshold > 100
    ) return null
    if (!action.returnUrl.startsWith('/') || action.returnUrl.startsWith('//') || action.returnUrl.startsWith('/\\')) return null
    if (currentUrl && action.returnUrl !== currentUrl) return null
    return action
  } catch {
    return null
  }
}
