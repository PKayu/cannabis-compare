'use client'

import Link from 'next/link'
import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { money, updatedLabel, type PriceGap } from '@/lib/product-contracts'

/** Homepage board of packages listed at different prices. Shows nothing if there are none to compare. */
export default function PriceBoard() {
  const [gaps, setGaps] = useState<PriceGap[] | null>(null)
  useEffect(() => {
    let current = true
    api.products.priceGaps()
      .then(response => { if (current) setGaps(response.data) })
      .catch(() => { if (current) setGaps([]) })
    return () => { current = false }
  }, [])

  if (gaps?.length === 0) return null
  const oldest = gaps?.map(gap => gap.last_checked).filter((value): value is string => value !== null).sort()[0]

  return <section aria-labelledby="price-board-title" aria-busy={gaps === null} className="border-b border-bloom-ink/15 bg-bloom-parchment py-14 text-bloom-ink sm:py-20">
    <div className="bloom-container grid gap-8 lg:grid-cols-[minmax(0,0.7fr)_minmax(0,1.3fr)] lg:items-center lg:gap-14">
      <div>
        <h2 id="price-board-title" className="bloom-title text-4xl text-bloom-navy sm:text-5xl">Same package, different price.</h2>
        <p className="mt-4 max-w-md leading-relaxed">What you pay can depend on where you stop. These are listed in stock at more than one Utah dispensary right now.</p>
      </div>
      <div className="bloom-dark min-w-0 rounded-[2rem] bg-bloom-navy px-5 py-3 text-bloom-cream shadow-[6px_6px_0_#102A32] sm:px-8 sm:py-5">
        {gaps === null ? <p role="status" className="flex min-h-[26rem] items-center justify-center text-bloom-cream/85">Checking today’s prices…</p> : <>
          <ul className="divide-y divide-bloom-cream/20">
            {gaps.map(gap => <li key={`${gap.id}-${gap.weight}`}>
              <Link href={`/products/${gap.variant_id ?? gap.id}`} className="group grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-5 py-4">
                <span className="min-w-0">
                  <span className="block font-bold leading-snug underline-offset-4 group-hover:underline sm:text-lg">{gap.name}</span>
                  <span className="mt-1 block text-sm text-bloom-cream/85">{gap.brand ?? 'Brand not reported'} · {gap.weight}</span>
                </span>
                <span className="text-right tabular-nums">
                  <span className="block whitespace-nowrap text-lg font-bold sm:text-2xl">{money(gap.min_price)} <span className="text-base font-normal text-bloom-cream/85">to {money(gap.max_price)}</span></span>
                  <span className="mt-1 block text-sm font-bold text-bloom-mustard">{money(gap.max_price - gap.min_price)} apart</span>
                </span>
              </Link>
            </li>)}
          </ul>
          <p className="border-t border-bloom-cream/20 py-3 text-xs leading-relaxed text-bloom-cream/85">{updatedLabel(oldest ?? null)}. Before tax and promotions. Confirm the package and price with the dispensary.</p>
        </>}
      </div>
    </div>
  </section>
}
