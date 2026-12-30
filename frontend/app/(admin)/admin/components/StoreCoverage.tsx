'use client'

import React, { useState } from 'react'
import Link from 'next/link'
import { api } from '@/lib/api'

export interface Coverage {
  sold_out: number
  single_dispensary: number
  two_dispensaries: number
  three_dispensaries: number
  four_plus_dispensaries: number
  multi_dispensary: number
}

interface SharedProduct {
  id: string
  name: string
  product_type: string
  brand: string | null
  dispensary_count: number
  dispensaries: string[]
}

/** How many products can be compared across stores, with the list on request. */
export function StoreCoverage({ coverage }: { coverage: Coverage }) {
  const [products, setProducts] = useState<SharedProduct[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)

  const loadProducts = async () => {
    setLoading(true)
    setError(false)
    try {
      const res = await api.admin.quality.crossDispensaryProducts({ min_dispensaries: 2, limit: 500 })
      setProducts(res.data.products)
    } catch {
      setError(true)
    } finally {
      setLoading(false)
    }
  }

  const counts = [
    ['1 store', coverage.single_dispensary],
    ['2 stores', coverage.two_dispensaries],
    ['3 stores', coverage.three_dispensaries],
    ['4+ stores', coverage.four_plus_dispensaries],
  ]

  return (
    <section className="mb-8">
      <div className="flex items-center justify-between gap-3 mb-3">
        <h2 className="text-lg font-semibold text-gray-900">
          {coverage.multi_dispensary} products can be compared across stores
        </h2>
        <button
          onClick={() => (products ? setProducts(null) : loadProducts())}
          disabled={loading}
          className="px-3 py-1.5 text-sm font-medium bg-white border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 disabled:opacity-50"
        >
          {loading ? 'Loading…' : products ? 'Hide list' : 'Show list'}
        </button>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {counts.map(([label, count]) => (
          <div key={label} className="p-3 rounded-lg border bg-white">
            <p className="text-xs font-medium text-gray-500">In stock at {label}</p>
            <p className="text-2xl font-bold text-gray-900 mt-1">{count}</p>
          </div>
        ))}
      </div>
      {error && <p className="mt-3 text-sm text-red-700">Could not load the list. Try again.</p>}
      {products && (
        <>
          <div className="mt-3 bg-white rounded-lg border overflow-auto max-h-96">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b sticky top-0">
                <tr>
                  {['Product', 'Brand', 'Type', 'Stores'].map((h) => (
                    <th key={h} className="text-left px-4 py-2 font-medium text-gray-700">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y">
                {products.map((p) => (
                  <tr key={p.id} className="hover:bg-gray-50">
                    <td className="px-4 py-2">
                      <Link href={`/products/${p.id}`} className="font-medium text-cannabis-700 hover:underline">
                        {p.name}
                      </Link>
                    </td>
                    <td className="px-4 py-2 text-gray-600">{p.brand ?? '—'}</td>
                    <td className="px-4 py-2 text-gray-600">{p.product_type}</td>
                    <td className="px-4 py-2 text-gray-600">
                      <span className="font-medium">{p.dispensary_count}:</span> {p.dispensaries.join(', ')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {products.length < coverage.multi_dispensary && (
            <p className="mt-2 text-xs text-gray-500">
              Showing the {products.length} sold at the most stores.
            </p>
          )}
        </>
      )}
    </section>
  )
}
