'use client'

import Image from 'next/image'
import Link from 'next/link'
import { useParams } from 'next/navigation'
import { useEffect, useState } from 'react'
import CurrentPromotions from '@/components/CurrentPromotions'
import DispensaryInventory from '@/components/DispensaryInventory'
import JourneyState from '@/components/bloom/JourneyState'
import { api } from '@/lib/api'
import { dispensaryDestination, type DispensaryDetail } from '@/lib/dispensary-contracts'

type DetailError = 'missing' | 'error' | null

export default function DispensaryDetailPage() {
  const params = useParams()
  const dispensaryId = params.id as string
  const [dispensary, setDispensary] = useState<DispensaryDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<DetailError>(null)
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    if (!dispensaryId) return

    let active = true
    setDispensary(null)
    setLoading(true)
    setError(null)

    api.dispensaries.get(dispensaryId)
      .then((response) => {
        if (active) setDispensary(response.data)
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.status === 404 ? 'missing' : 'error')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [dispensaryId, retry])

  if (loading) {
    return (
      <div className="bloom-page bloom-leaf-field min-h-screen">
        <div className="bloom-container py-12">
          <JourneyState busy title="Loading dispensary…">
            <p>Gathering location, offers, and inventory.</p>
          </JourneyState>
        </div>
      </div>
    )
  }

  if (!dispensary) {
    return (
      <div className="bloom-page bloom-leaf-field min-h-screen">
        <div className="bloom-container py-12">
          <JourneyState
            error
            title={error === 'missing' ? 'This dispensary could not be found' : 'Dispensary details could not be loaded'}
          >
            <p>
              {error === 'missing'
                ? 'The location may have changed. Browse available dispensaries to continue.'
                : 'Try loading this dispensary again. No detail or inventory data is shown until it responds.'}
            </p>
            <div className="mt-5 flex flex-wrap gap-3">
              {error !== 'missing' && (
                <button type="button" className="bloom-button" onClick={() => setRetry((value) => value + 1)}>Try again</button>
              )}
              <Link href="/dispensaries" className="bloom-button-secondary">Browse dispensaries</Link>
            </div>
          </JourneyState>
        </div>
      </div>
    )
  }

  const destination = dispensaryDestination(dispensary.website)

  return (
    <div className="bloom-page bloom-leaf-field min-h-screen">
      <section className="relative isolate min-h-[16rem] overflow-hidden border-b border-bloom-cream/20">
        <Image
          src="/images/mountain-bloom/groovy-van-hero.png"
          alt=""
          aria-hidden="true"
          fill
          priority
          unoptimized
          sizes="100vw"
          className="object-cover object-[center_38%]"
        />
        <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-b from-bloom-navy/85 via-bloom-navy/55 to-bloom-blue/95" />
        <div className="bloom-container relative z-10 py-7 sm:py-10">
          <nav aria-label="Breadcrumb" className="text-sm text-bloom-cream/80">
            <Link href="/" className="underline underline-offset-4 hover:text-bloom-mustard">Home</Link>
            <span aria-hidden="true"> / </span>
            <Link href="/dispensaries" className="underline underline-offset-4 hover:text-bloom-mustard">Dispensaries</Link>
            <span aria-hidden="true"> / </span>
            <span>{dispensary.name}</span>
          </nav>

          <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_auto]">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-bloom-mustard">Dispensary inventory</p>
              <h1 className="bloom-title mt-2 text-5xl sm:text-6xl">{dispensary.name}</h1>
              <p className="mt-4 text-bloom-cream/90">
                {dispensary.location || 'Location not reported'}
                {dispensary.hours ? ` · ${dispensary.hours}` : ' · Hours not reported'}
              </p>
              <p className="mt-3 max-w-xl text-sm leading-relaxed text-bloom-cream/80">
                Inventory and offers can change. Confirm eligibility, availability, taxes, and final price with the dispensary.
              </p>
            </div>
            {destination && (
              <div className="flex max-w-xs flex-col items-start gap-3">
                <a href={destination} target="_blank" rel="noopener noreferrer" className="bloom-button">
                  Visit dispensary website <span aria-hidden="true">↗</span>
                  <span className="sr-only"> — opens in a new tab</span>
                </a>
                <p className="text-xs leading-relaxed text-bloom-cream/80">
                  Opens the dispensary site in a new tab. Purchases happen there, not on Mountain Bloom.
                </p>
              </div>
            )}
          </div>

          <dl className="mt-8 grid max-w-xl grid-cols-2 gap-3">
            <div className="rounded-[1.25rem] border border-bloom-cream/25 bg-bloom-navy/50 p-4 backdrop-blur">
              <dt className="text-xs font-bold uppercase tracking-wider text-bloom-cream/75">In-stock listings</dt>
              <dd className="mt-1 text-2xl font-bold tabular-nums">{dispensary.product_count}</dd>
            </div>
            <div className="rounded-[1.25rem] border border-bloom-cream/25 bg-bloom-navy/50 p-4 backdrop-blur">
              <dt className="text-xs font-bold uppercase tracking-wider text-bloom-cream/75">Current offers</dt>
              <dd className="mt-1 text-2xl font-bold tabular-nums">{dispensary.promotions.length}</dd>
            </div>
          </dl>
        </div>
      </section>

      <section className="bloom-warm-surface">
        <div className="bloom-container space-y-12 py-8 sm:py-12">
          <section aria-labelledby="offers-title">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-bloom-navy/75">Dispensary-reported</p>
            <h2 id="offers-title" className="bloom-title mt-2 text-4xl">Current offers</h2>
            <div className="mt-5"><CurrentPromotions promotions={dispensary.promotions} /></div>
          </section>

          <section aria-labelledby="inventory-title">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-bloom-navy/75">Compare product details</p>
            <h2 id="inventory-title" className="bloom-title mt-2 text-4xl">Inventory</h2>
            <p className="mt-3 max-w-2xl text-sm leading-relaxed text-bloom-navy/75">
              These are current in-stock listings returned by the dispensary inventory API. Select a product to compare the same package across locations.
            </p>
            <div className="mt-6"><DispensaryInventory dispensaryId={dispensaryId} /></div>
          </section>
        </div>
      </section>
    </div>
  )
}
