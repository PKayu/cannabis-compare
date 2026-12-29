'use client'

import Image from 'next/image'
import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import DispensaryList from '@/components/DispensaryList'
import JourneyState from '@/components/bloom/JourneyState'
import { api } from '@/lib/api'
import type { DispensarySummary } from '@/lib/dispensary-contracts'

export default function DispensariesPage() {
  const [dispensaries, setDispensaries] = useState<DispensarySummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)

  const loadDispensaries = useCallback(async () => {
    try {
      setLoading(true)
      setError(false)
      const response = await api.dispensaries.list()
      setDispensaries(response.data)
    } catch {
      setDispensaries([])
      setError(true)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadDispensaries()
  }, [loadDispensaries])

  return (
    <div className="bloom-page bloom-leaf-field min-h-screen">
      <section className="relative isolate h-64 overflow-hidden border-b border-bloom-cream/20 sm:h-72">
        <Image
          src="/images/mountain-bloom/groovy-van-hero.png"
          alt=""
          aria-hidden="true"
          fill
          priority
          unoptimized
          sizes="100vw"
          className="object-cover object-[center_36%]"
        />
        <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-b from-bloom-navy/80 via-bloom-navy/35 to-bloom-blue/95" />
        <div className="bloom-container relative z-10 flex h-full flex-col py-6 sm:py-8">
          <nav aria-label="Breadcrumb" className="text-sm text-bloom-cream/80">
            <Link href="/" className="underline underline-offset-4 hover:text-bloom-mustard">Home</Link>
            <span aria-hidden="true"> / </span>
            <span>Dispensaries</span>
          </nav>
          <div className="mt-auto flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.2em] text-bloom-mustard">Utah dispensary directory</p>
              <h1 className="bloom-title mt-2 text-5xl sm:text-6xl">Dispensaries</h1>
              <p className="mt-2 max-w-xl text-sm leading-relaxed text-bloom-cream sm:text-base">
                Browse current inventory and offers, then continue to a dispensary website when you are ready.
              </p>
            </div>
            {!loading && !error && (
              <p className="rounded-full border border-bloom-cream/30 bg-bloom-navy/55 px-4 py-2 text-sm font-bold backdrop-blur">
                {dispensaries.length} {dispensaries.length === 1 ? 'location' : 'locations'}
              </p>
            )}
          </div>
        </div>
      </section>

      <section className="bloom-warm-surface min-h-[55vh]">
        <div className="bloom-container py-8 sm:py-12">
          {loading ? (
            <JourneyState busy title="Loading dispensaries…">
              <p>Finding current locations and inventory.</p>
            </JourneyState>
          ) : error ? (
            <JourneyState error title="Dispensaries could not be loaded">
              <p>Try again in a moment. No locations are shown until the directory responds.</p>
              <button type="button" onClick={loadDispensaries} className="bloom-button mt-5">Try again</button>
            </JourneyState>
          ) : dispensaries.length === 0 ? (
            <JourneyState title="No dispensaries are available right now">
              <p>We do not substitute sample locations when the directory is empty.</p>
              <button type="button" onClick={loadDispensaries} className="bloom-button-secondary mt-5">Refresh locations</button>
            </JourneyState>
          ) : (
            <DispensaryList dispensaries={dispensaries} />
          )}
        </div>
      </section>
    </div>
  )
}
