/** Public API shapes. Keep nulls explicit; prices belong to variants. */
export interface SearchProduct {
  id: string
  name: string
  brand: string | null
  type: string
  thc: number | null
  cbd: number | null
  min_price: number
  max_price: number
  dispensary_count: number
  available_weights?: string[]
  /** Best rate among the prices shown, only for products sold by weight */
  price_per_gram?: number | null
  /** Package size in grams that rate is for */
  price_per_gram_size?: number | null
  relevance_score: number
}

/** Choices for the search filters, limited to what is in stock. Sizes are in grams. */
export interface FilterOptions {
  dispensaries: { id: string; name: string }[]
  brands: string[]
  sizes: number[]
}

/** The same package listed at different prices right now. */
export interface PriceGap {
  id: string
  /** Missing while an older API is still being replaced */
  variant_id?: string
  name: string
  brand: string | null
  type: string
  weight: string
  min_price: number
  max_price: number
  dispensary_count: number
  last_checked: string | null
}

export interface Variant { id: string; weight: string | null; weight_grams: number | null }
export interface ProductDetail {
  id: string
  name: string
  brand: string | null
  brand_id: string | null
  product_type: string
  thc_percentage: number | null
  cbd_percentage: number | null
  is_master: boolean
  normalization_confidence: number | null
  variants: Variant[]
  created_at: string | null
  updated_at: string | null
}
export interface ProductOffer {
  dispensary_id: string
  dispensary_name: string
  dispensary_location: string | null
  dispensary_hours: string | null
  dispensary_website: string | null
  product_url: string | null
  msrp: number
  deal_price: number | null
  savings: number | null
  savings_percentage: number | null
  in_stock: boolean
  promotion: {
    id: string
    title: string
    description: string | null
    discount_percentage: number | null
    discount_amount: number | null
  } | null
  last_updated: string | null
}
export interface WeightGroup { variant_id: string; weight: string | null; weight_grams: number | null; prices: ProductOffer[] }
export interface RelatedProduct {
  id: string
  name: string
  brand: string | null
  product_type: string
  thc_percentage: number | null
  cbd_percentage: number | null
  min_price: number | null
  max_price: number | null
  similarity_score?: number
}
export interface PriceHistoryPoint { date: string; min: number; max: number; avg: number }

export const money = (value: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(value)
export const potency = (value: number | null | undefined) => value == null ? 'Not reported' : `${value}%`
export const offerPrice = (offer: ProductOffer) => offer.deal_price ?? offer.msrp

const inStock = (group: WeightGroup) => group.prices.some(offer => offer.in_stock)

/** The size to open with: the one asked for, else the smallest that can be bought now. */
export const startingGroup = (groups: WeightGroup[], variantId: string): WeightGroup | undefined =>
  groups.find(group => group.variant_id === variantId) ?? groups.find(inStock) ?? groups[0]

/** Listed, but sold out everywhere. A size without any price is unknown instead. */
export const soldOut = (group: WeightGroup) => group.prices.length > 0 && !inStock(group)

/** Preserve package boundaries, including unknown sizes and variants without prices. */
export function comparisonGroups(product: ProductDetail, groups: WeightGroup[]): WeightGroup[] {
  const known = new Set(groups.map(group => group.variant_id))
  return [...groups, ...product.variants.filter(variant => !known.has(variant.id)).map(variant => ({
    variant_id: variant.id, weight: variant.weight, weight_grams: variant.weight_grams, prices: [],
  }))]
}

/** Accept explicit web URLs or bare domains from scrapers, never credentials or other schemes. */
export function safeDispensaryUrl(raw: string | null): string | null {
  if (!raw?.trim()) return null
  const value = raw.trim()
  if (/^[a-z][a-z\d+.-]*:/i.test(value) && !/^https?:\/\//i.test(value)) return null
  if (value.startsWith('/') || /[\s\\]/.test(value)) return null
  try {
    const url = new URL(/^https?:\/\//i.test(value) ? value : `https://${value}`)
    if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password || !url.hostname.includes('.')) return null
    return url.href
  } catch { return null }
}

export function offerDestination(offer: ProductOffer) {
  const product = safeDispensaryUrl(offer.product_url)
  if (product) return { href: product, label: 'View at dispensary' }
  const website = safeDispensaryUrl(offer.dispensary_website)
  return website ? { href: website, label: 'Visit dispensary website' } : null
}

export function updatedLabel(value: string | null): string {
  if (!value) return 'Last checked date not reported'
  // The API sends UTC times without saying so; browsers would read them as local time
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/.test(value) ? value : `${value}Z`)
  if (Number.isNaN(date.getTime())) return 'Last checked date not reported'
  return `Last checked ${date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'America/Denver' })}`
}
