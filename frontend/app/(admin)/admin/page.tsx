'use client'

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import { api } from '@/lib/api'
import { RecentDots, StatusBadge, timeAgo } from './components/ScrapeStatus'
import { Coverage, StoreCoverage } from './components/StoreCoverage'
import { StoreHealth } from './components/types'

interface Dashboard {
  flags: { pending: number }
  products: { in_stock: number; hidden_in_stock: number }
  prices: { suspicious: number }
}

interface StorePrice {
  dispensary_name: string
  price: number
  url: string | null
}

interface SuspiciousPrice {
  variant_id: string
  product_id: string
  product_name: string
  weight: string | null
  lowest: StorePrice
  highest: StorePrice
  ratio: number
}

interface Quality {
  thc_product_count: number
  missing_thc_count: number
  missing_thc_pct: number
  unknown_brand_count: number
}

export default function AdminOverviewPage() {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [stores, setStores] = useState<StoreHealth[] | null>(null)
  const [prices, setPrices] = useState<SuspiciousPrice[] | null>(null)
  const [quality, setQuality] = useState<Quality | null>(null)
  const [coverage, setCoverage] = useState<Coverage | null>(null)
  const [failed, setFailed] = useState(false)
  const [loading, setLoading] = useState(true)
  const [checking, setChecking] = useState<string | null>(null)
  const [checkError, setCheckError] = useState<string | null>(null)

  // Prices an admin confirmed leave the list until one of them changes
  const markCorrect = async (variantId: string) => {
    setChecking(variantId)
    setCheckError(null)
    try {
      await api.admin.quality.markPriceCorrect(variantId)
      setPrices((rows) => rows?.filter((row) => row.variant_id !== variantId) ?? rows)
      setDashboard((d) => d && { ...d, prices: { suspicious: Math.max(0, d.prices.suspicious - 1) } })
    } catch (error: any) {
      setCheckError(error?.response?.data?.detail || 'That price could not be marked as correct. Try again.')
    } finally {
      setChecking(null)
    }
  }

  useEffect(() => {
    // One failing part must not hide the others
    const load = async <T,>(request: Promise<{ data: T }>, set: (data: T) => void) => {
      try {
        set((await request).data)
      } catch {
        setFailed(true)
      }
    }
    Promise.all([
      load(api.admin.dashboard(), setDashboard),
      load(api.admin.scrapers.health(), setStores),
      load(api.admin.quality.priceCheck(), setPrices),
      load(api.admin.quality.metrics(), setQuality),
      load(api.admin.quality.dispensaryCoverage(), setCoverage),
    ]).then(() => setLoading(false))
  }, [])

  if (loading) {
    return <div className="text-gray-500 py-12 text-center">Loading overview...</div>
  }

  const scheduled = stores?.filter((s) => s.scheduled) ?? []
  const healthy = scheduled.filter((s) => s.state === 'healthy').length

  return (
    <div>
      {failed && (
        <div className="mb-4 bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg text-sm">
          Some numbers could not be loaded. Check that you are signed in as an admin, then reload the page.
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <StatCard
          label="Waiting for review"
          value={dashboard?.flags.pending}
          note={dashboard ? `${dashboard.products.hidden_in_stock} in-stock products hidden from shoppers` : undefined}
          warn={!!dashboard?.flags.pending}
          href="/admin/cleanup"
        />
        <StatCard
          label="Stores up to date"
          value={stores ? `${healthy}/${scheduled.length}` : undefined}
          note="Scheduled stores only"
          warn={healthy < scheduled.length}
          href="/admin/scrapers"
        />
        <StatCard
          label="Prices to check"
          value={dashboard?.prices.suspicious}
          note="One store charges double or more"
          warn={!!dashboard?.prices.suspicious}
          href="#prices"
        />
        <StatCard label="Products in stock" value={dashboard?.products.in_stock} note="Visible to shoppers" />
      </div>

      {prices && (
        <section id="prices" className="mb-8">
          <h2 className="text-lg font-semibold text-gray-900 mb-1">Prices to check</h2>
          <p className="text-sm text-gray-500 mb-3">
            The same product and size, where one store charges at least twice as much as another. Often a wrong match or a misread price.
            If the prices are right, mark them correct and they leave this list until one of them changes.
          </p>
          {checkError && <p className="text-sm text-red-700 mb-3" role="alert">{checkError}</p>}
          {prices.length === 0 ? (
            <div className="bg-white rounded-lg border p-6 text-center text-gray-500">No suspicious prices.</div>
          ) : (
            <div className="bg-white rounded-lg border overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 border-b">
                  <tr>
                    {['Product', 'Size', 'Lowest', 'Highest', 'Difference', ''].map((h) => (
                      <th key={h} className="text-left px-4 py-2 font-medium text-gray-700">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {prices.map((p) => (
                    <tr key={p.variant_id} className="hover:bg-gray-50">
                      <td className="px-4 py-2">
                        <Link href={`/products/${p.product_id}`} className="font-medium text-cannabis-700 hover:underline">
                          {p.product_name}
                        </Link>
                      </td>
                      <td className="px-4 py-2 text-gray-600">{p.weight ?? '—'}</td>
                      <td className="px-4 py-2"><StorePriceLink listing={p.lowest} /></td>
                      <td className="px-4 py-2"><StorePriceLink listing={p.highest} /></td>
                      <td className="px-4 py-2 font-medium">{p.ratio}x</td>
                      <td className="px-4 py-2 text-right">
                        <button
                          type="button"
                          onClick={() => markCorrect(p.variant_id)}
                          disabled={checking === p.variant_id}
                          className="whitespace-nowrap px-3 py-1 text-xs font-medium border border-gray-300 rounded-md hover:bg-gray-50 disabled:opacity-50"
                        >
                          {checking === p.variant_id ? 'Saving…' : 'Prices are correct'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {quality && (
        <section className="mb-8">
          <h2 className="text-lg font-semibold text-gray-900 mb-3">Missing information</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <StatCard
              label="No THC listed"
              value={`${quality.missing_thc_pct}%`}
              note={`${quality.missing_thc_count} of ${quality.thc_product_count} in-stock flower, vapes and concentrates`}
            />
            <StatCard label="Unknown brand" value={quality.unknown_brand_count} note="In-stock products shoppers can see" />
          </div>
        </section>
      )}

      {coverage && <StoreCoverage coverage={coverage} />}

      {stores && (
        <section>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold text-gray-900">Latest scrapes</h2>
            <Link href="/admin/scrapers" className="text-sm font-medium text-cannabis-700 hover:underline">
              All store details
            </Link>
          </div>
          <div className="bg-white rounded-lg border divide-y">
            {scheduled.map((s) => (
              <div key={s.scraper_id} className="px-4 py-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                <span className="font-medium flex-1 min-w-48">{s.scraper_name}</span>
                <RecentDots statuses={s.recent_statuses} />
                <span className="text-gray-600 w-28">{s.last_products_found ?? 0} products</span>
                <span className="text-gray-600 w-20">{timeAgo(s.last_run_at)}</span>
                <span className="w-16"><StatusBadge status={s.state} /></span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}

function StorePriceLink({ listing }: { listing: StorePrice }) {
  const text = `$${listing.price.toFixed(2)} at ${listing.dispensary_name}`
  if (!listing.url) return <span className="text-gray-600">{text}</span>
  return (
    <a href={listing.url} target="_blank" rel="noopener noreferrer" className="text-cannabis-700 hover:underline">
      {text}
    </a>
  )
}

function StatCard({ label, value, note, warn, href }: {
  label: string
  value?: string | number
  note?: string
  warn?: boolean
  href?: string
}) {
  const card = (
    <div className={`h-full p-4 rounded-lg border ${warn ? 'bg-yellow-50 border-yellow-300' : 'bg-white border-gray-200'}`}>
      <p className="text-sm font-medium text-gray-600">{label}</p>
      <p className="text-3xl font-bold text-gray-900 mt-1">{value ?? '—'}</p>
      {note && <p className="text-xs text-gray-500 mt-1">{note}</p>}
    </div>
  )
  return href ? <Link href={href}>{card}</Link> : card
}
