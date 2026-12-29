'use client'

import Link from 'next/link'
import { useEffect, useState } from 'react'
import JourneyState from '@/components/bloom/JourneyState'
import { api } from '@/lib/api'
import { inventoryUpdatedLabel, potencyLabel, type InventoryItem } from '@/lib/dispensary-contracts'
import { money } from '@/lib/product-contracts'

const productTypes = [
  { value: 'All', label: 'All formats' },
  { value: 'flower', label: 'Flower' },
  { value: 'vaporizer', label: 'Vape' },
  { value: 'edible', label: 'Edible' },
  { value: 'concentrate', label: 'Concentrate' },
  { value: 'tincture', label: 'Tincture' },
  { value: 'topical', label: 'Topical' },
]

const sortOptions = [
  { value: 'name', label: 'Name' },
  { value: 'price_low', label: 'Price: low to high' },
  { value: 'price_high', label: 'Price: high to low' },
  { value: 'thc', label: 'THC' },
  { value: 'cbd', label: 'CBD' },
]

function formatProductType(value: string) {
  return value ? `${value.charAt(0).toUpperCase()}${value.slice(1)}` : 'Format not reported'
}

export default function DispensaryInventory({ dispensaryId }: { dispensaryId: string }) {
  const [inventory, setInventory] = useState<InventoryItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [productType, setProductType] = useState('All')
  const [sortBy, setSortBy] = useState('name')
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    let active = true
    const params: Record<string, string> = { sort_by: sortBy }
    if (productType !== 'All') params.product_type = productType

    setLoading(true)
    setError(false)
    setInventory([])

    api.dispensaries.getInventory(dispensaryId, params)
      .then((response) => {
        if (active) setInventory(response.data)
      })
      .catch(() => {
        if (active) setError(true)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [dispensaryId, productType, retry, sortBy])

  const productHref = (id: string) => `/products/${id}?returnTo=${encodeURIComponent(`/dispensaries/${dispensaryId}`)}`

  return (
    <div>
      <div className="mb-6 flex flex-col gap-4 rounded-[1.5rem] border border-bloom-cream/30 bg-bloom-blue p-4 text-bloom-cream shadow-[3px_3px_0_#102A32] sm:p-5 lg:flex-row lg:items-end lg:justify-between">
        <fieldset>
          <legend className="mb-3 text-sm font-bold">Filter inventory</legend>
          <div className="flex flex-wrap gap-2">
            {productTypes.map((type) => (
              <button
                type="button"
                key={type.value}
                onClick={() => setProductType(type.value)}
                aria-pressed={productType === type.value}
                className={`min-h-[44px] rounded-full border px-4 text-sm font-bold ${
                  productType === type.value
                    ? 'border-bloom-ink bg-bloom-orange text-bloom-ink'
                    : 'border-bloom-cream/30 bg-bloom-cream/10 text-bloom-cream'
                }`}
              >
                {type.label}
              </button>
            ))}
          </div>
        </fieldset>

        <label className="grid gap-2 text-sm font-bold">
          Sort inventory
          <select
            aria-label="Sort inventory"
            value={sortBy}
            onChange={(event) => setSortBy(event.target.value)}
            className="min-h-[44px] rounded-full border border-bloom-cream/30 bg-bloom-cream px-4 text-bloom-ink"
          >
            {sortOptions.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>
        </label>
      </div>

      <div aria-live="polite" aria-busy={loading}>
        {loading ? (
          <JourneyState busy title="Loading inventory…">
            <p>Checking current in-stock listings.</p>
          </JourneyState>
        ) : error ? (
          <JourneyState error title="Inventory could not be loaded">
            <p>Dispensary details are still available. Try the inventory again.</p>
            <button type="button" className="bloom-button mt-5" onClick={() => setRetry((value) => value + 1)}>Retry inventory</button>
          </JourneyState>
        ) : inventory.length === 0 ? (
          <JourneyState title="No in-stock listings match this filter">
            <p>Try another format. An empty inventory does not mean the dispensary is closed or has no products.</p>
          </JourneyState>
        ) : (
          <>
            <p role="status" className="mb-4 text-sm text-bloom-navy/75">
              {inventory.length} current {inventory.length === 1 ? 'listing' : 'listings'}
              {productType !== 'All' ? ` in ${productType}` : ''}
            </p>
            <div className="grid gap-4 lg:grid-cols-2">
              {inventory.map((item) => (
                <article key={`${item.variant_id}-${item.price}`} className="bloom-card min-w-0 p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-xs font-bold uppercase tracking-wider text-bloom-navy/75">
                        {formatProductType(item.product_type)} {item.weight ? `· ${item.weight}` : '· Size not reported'}
                      </p>
                      <h3 className="mt-1 text-xl font-bold">
                        <Link
                          href={productHref(item.product_id)}
                          className="inline-flex min-h-[44px] items-center underline decoration-bloom-ink/30 underline-offset-4 hover:decoration-bloom-ink"
                        >
                          {item.product_name}
                        </Link>
                      </h3>
                      <p className="text-sm text-bloom-navy/75">{item.brand || 'Brand not reported'}</p>
                    </div>
                    <div className="shrink-0 text-right tabular-nums">
                      <p className="text-xs font-bold uppercase tracking-wider text-bloom-navy/75">Listed</p>
                      <p className="mt-1 text-2xl font-bold">{money(item.price)}</p>
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 border-t border-bloom-ink/20 pt-4 text-sm">
                    <span>{potencyLabel('THC', item.thc_percentage)}</span>
                    <span>{potencyLabel('CBD', item.cbd_percentage)}</span>
                    <span className="font-bold">{item.in_stock ? 'Listed in stock' : 'Out of stock'}</span>
                  </div>
                  <p className="mt-3 text-xs text-bloom-navy/75">
                    {inventoryUpdatedLabel(item.last_updated)} · Confirm final availability and price with the dispensary.
                  </p>
                </article>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
