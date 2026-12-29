'use client'

import Image from 'next/image'
import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import JourneyState from '@/components/bloom/JourneyState'
import { ProtectedRoute } from '@/components/ProtectedRoute'
import { api } from '@/lib/api'

interface WatchlistItem {
  id: string
  product_id: string
  product_name: string
  product_type: string
  alert_on_stock: boolean
  alert_on_price_drop: boolean
  price_drop_threshold: number | null
  created_at: string
}

function formatProductType(value: string) {
  return value ? value.charAt(0).toUpperCase() + value.slice(1) : 'Type not reported'
}

function WatchlistContent() {
  const [items, setItems] = useState<WatchlistItem[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState(false)
  const [confirmingId, setConfirmingId] = useState<string | null>(null)
  const [pendingId, setPendingId] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  const loadWatchlist = useCallback(async () => {
    setLoading(true)
    setLoadError(false)
    setActionError(null)
    try {
      const response = await api.watchlist.list()
      setItems(response.data)
    } catch (error) {
      console.error('Failed to load watchlist:', error)
      setItems([])
      setLoadError(true)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadWatchlist()
  }, [loadWatchlist])

  const handleRemove = async (productId: string) => {
    setPendingId(productId)
    setActionError(null)
    try {
      await api.watchlist.remove(productId)
      setItems((current) => current.filter((item) => item.product_id !== productId))
      setConfirmingId(null)
    } catch (error) {
      console.error('Failed to remove from watchlist:', error)
      setActionError('That product could not be removed. Your saved list is unchanged; try again.')
    } finally {
      setPendingId(null)
    }
  }

  const handleThreshold = async (productId: string, threshold: number) => {
    const previous = items.find((item) => item.product_id === productId)?.price_drop_threshold ?? null
    setItems((current) => current.map((item) => item.product_id === productId
      ? { ...item, price_drop_threshold: threshold }
      : item))
    setPendingId(productId)
    setActionError(null)

    try {
      await api.watchlist.update(productId, { price_drop_threshold: threshold })
    } catch (error) {
      console.error('Failed to update watchlist threshold:', error)
      setItems((current) => current.map((item) => item.product_id === productId
        ? { ...item, price_drop_threshold: previous }
        : item))
      setActionError('The alert threshold could not be updated. The previous setting is still active.')
    } finally {
      setPendingId(null)
    }
  }

  return (
    <div className="bloom-page bloom-leaf-field min-h-screen">
      <section className="relative isolate min-h-[17rem] overflow-hidden border-b border-bloom-cream/20">
        <Image
          src="/images/mountain-bloom/groovy-van-hero.png"
          alt=""
          aria-hidden="true"
          fill
          priority
          unoptimized
          sizes="100vw"
          className="object-cover object-[center_42%]"
        />
        <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-b from-bloom-navy/85 via-bloom-navy/55 to-bloom-blue/95" />
        <div className="bloom-container relative z-10 flex min-h-[17rem] flex-col py-7 sm:py-10">
          <nav aria-label="Breadcrumb" className="text-sm text-bloom-cream/80">
            <Link href="/" className="underline underline-offset-4 hover:text-bloom-mustard">Home</Link>
            <span aria-hidden="true"> / </span>
            <span>Saved products</span>
          </nav>
          <div className="mt-auto max-w-2xl">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-bloom-mustard">Your watchlist</p>
            <h1 className="bloom-title mt-2 text-5xl sm:text-6xl">Saved products</h1>
            <p className="mt-3 text-sm leading-relaxed text-bloom-cream/90 sm:text-base">
              Keep products together, set a percentage price-drop threshold, and return to the live comparison before you choose.
            </p>
          </div>
        </div>
      </section>

      <section className="bloom-warm-surface min-h-[55vh]">
        <div className="bloom-container py-8 sm:py-12">
          {loading ? (
            <JourneyState busy title="Loading saved products…">
              <p>Checking your watchlist and alert settings.</p>
            </JourneyState>
          ) : loadError ? (
            <JourneyState error title="Saved products could not be loaded">
              <p>Your list has not been changed. Try the request again when you are ready.</p>
              <button type="button" onClick={loadWatchlist} className="bloom-button mt-5">Try again</button>
            </JourneyState>
          ) : items.length === 0 ? (
            <JourneyState title="Your saved list is ready for a first product">
              <p>Search by product or brand, compare package sizes, then choose “Save product” on a product page.</p>
              <Link href="/products/search" className="bloom-button mt-5">Discover products</Link>
            </JourneyState>
          ) : (
            <>
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <p className="text-xs font-bold uppercase tracking-[0.18em] text-bloom-navy/75">Current list</p>
                  <h2 className="bloom-title mt-2 text-4xl">Watching {items.length} {items.length === 1 ? 'product' : 'products'}</h2>
                </div>
                <Link href="/products/search" className="bloom-button-secondary">Find another product</Link>
              </div>

              {actionError && (
                <div role="alert" className="mt-6 rounded-[1.25rem] border border-bloom-error bg-bloom-cream p-4 font-bold text-bloom-error">
                  {actionError}
                </div>
              )}

              <ul className="mt-7 grid gap-5 lg:grid-cols-2">
                {items.map((item, index) => {
                  const isPending = pendingId === item.product_id
                  const thresholdId = `threshold-${item.product_id}`
                  return (
                    <li key={item.id} className={`bloom-card min-w-0 p-5 sm:p-6 ${index % 3 === 1 ? 'lg:translate-y-4' : ''}`}>
                      <div className="flex min-w-0 flex-col gap-5 sm:flex-row sm:items-start sm:justify-between">
                        <div className="min-w-0">
                          <p className="text-xs font-bold uppercase tracking-[0.16em] text-bloom-navy/75">{formatProductType(item.product_type)}</p>
                          <h3 className="mt-2 text-2xl font-bold leading-tight">
                            <Link href={`/products/${item.product_id}?returnTo=${encodeURIComponent('/watchlist')}`} className="underline decoration-2 underline-offset-4 hover:text-bloom-cream">
                              {item.product_name}
                            </Link>
                          </h3>
                        </div>
                        <span className="w-fit rounded-full border border-bloom-ink bg-bloom-mustard px-3 py-1 text-xs font-bold">Saved</span>
                      </div>

                      <div className="mt-5 grid gap-3 sm:grid-cols-2">
                        <div className="rounded-[1.25rem] bg-bloom-cream/85 p-4">
                          <p className="text-xs font-bold uppercase tracking-wider text-bloom-muted">Stock alerts</p>
                          <p className="mt-1 font-bold">{item.alert_on_stock ? 'On' : 'Off'}</p>
                        </div>
                        <div className="rounded-[1.25rem] bg-bloom-cream/85 p-4">
                          <p className="text-xs font-bold uppercase tracking-wider text-bloom-muted">Price alerts</p>
                          <p className="mt-1 font-bold">{item.alert_on_price_drop ? 'On' : 'Off'}</p>
                        </div>
                      </div>

                      {item.alert_on_price_drop ? (
                        <div className="mt-5">
                          <label htmlFor={thresholdId} className="block text-sm font-bold">Notify me after a price drop of</label>
                          <select
                            id={thresholdId}
                            value={item.price_drop_threshold ?? 10}
                            disabled={isPending}
                            onChange={(event) => void handleThreshold(item.product_id, Number(event.target.value))}
                            className="mt-2 min-h-[44px] w-full rounded-full border border-bloom-ink bg-bloom-cream px-4 py-2 font-bold focus:outline-none focus:ring-2 focus:ring-bloom-navy sm:max-w-xs"
                          >
                            {[5, 10, 15, 20, 25].map((value) => <option key={value} value={value}>{value}% or more</option>)}
                          </select>
                        </div>
                      ) : (
                        <p className="mt-5 text-sm text-bloom-navy/75">Price-drop alerts are off for this product.</p>
                      )}

                      <div className="mt-6 border-t border-bloom-ink/20 pt-5">
                        {confirmingId === item.product_id ? (
                          <div role="group" aria-label={`Remove ${item.product_name}`} className="flex flex-wrap items-center gap-3">
                            <p className="w-full text-sm font-bold">Remove this product from your saved list?</p>
                            <button type="button" disabled={isPending} onClick={() => void handleRemove(item.product_id)} className="bloom-button">
                              {isPending ? 'Removing…' : 'Yes, remove'}
                            </button>
                            <button type="button" disabled={isPending} onClick={() => setConfirmingId(null)} className="bloom-button-secondary">Keep it</button>
                          </div>
                        ) : (
                          <button type="button" onClick={() => setConfirmingId(item.product_id)} className="min-h-[44px] font-bold underline decoration-2 underline-offset-4 hover:text-bloom-cream">
                            Remove from saved products
                          </button>
                        )}
                      </div>
                    </li>
                  )
                })}
              </ul>

              <aside className="mt-10 rounded-[2rem] border border-bloom-ink bg-bloom-blue p-6 text-bloom-cream shadow-[3px_3px_0_#102A32] sm:p-8" aria-labelledby="watchlist-alerts-title">
                <p className="text-xs font-bold uppercase tracking-[0.18em] text-bloom-mustard">Alert delivery</p>
                <h2 id="watchlist-alerts-title" className="mt-2 text-2xl font-bold">Choose how Mountain Bloom contacts you</h2>
                <p className="mt-3 max-w-2xl text-sm leading-relaxed text-bloom-cream/85">
                  Product settings above control what you watch. Your supported email and in-app delivery preferences live in notification settings.
                </p>
                <Link href="/profile/notifications" className="bloom-button mt-5">Notification settings</Link>
              </aside>
            </>
          )}
        </div>
      </section>
    </div>
  )
}

export default function WatchlistPage() {
  return (
    <ProtectedRoute>
      <WatchlistContent />
    </ProtectedRoute>
  )
}
