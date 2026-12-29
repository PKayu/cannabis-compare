import { safeDispensaryUrl, updatedLabel } from './product-contracts'

export interface DispensarySummary {
  id: string
  name: string
  location: string | null
  hours: string | null
  website: string | null
  product_count: number
  active_promotions: number
  created_at: string | null
}

export interface Promotion {
  id: string
  title: string
  description: string | null
  discount_percentage: number | null
  discount_amount: number | null
  recurring_pattern: string | null
  start_date: string
  end_date: string | null
}

export interface DispensaryDetail extends Omit<DispensarySummary, 'active_promotions'> {
  promotions: Promotion[]
}

export interface InventoryItem {
  product_id: string
  variant_id: string
  product_name: string
  brand: string | null
  product_type: string
  thc_percentage: number | null
  cbd_percentage: number | null
  weight: string | null
  weight_grams: number | null
  price: number
  in_stock: boolean
  last_updated: string | null
}

export const dispensaryDestination = (website: string | null) => safeDispensaryUrl(website)
export const inventoryUpdatedLabel = (value: string | null) => updatedLabel(value)
export const potencyLabel = (label: string, value: number | null) => (
  value == null ? `${label} not reported` : `${label} ${value}%`
)
