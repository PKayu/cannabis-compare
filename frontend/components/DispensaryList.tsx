import Link from 'next/link'
import { dispensaryDestination, type DispensarySummary } from '@/lib/dispensary-contracts'

interface DispensaryListProps {
  dispensaries: DispensarySummary[]
}

export default function DispensaryList({ dispensaries }: DispensaryListProps) {
  return (
    <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
      {dispensaries.map((dispensary) => {
        const destination = dispensaryDestination(dispensary.website)

        return (
          <article key={dispensary.id} className="bloom-card flex min-w-0 flex-col p-6">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-bold uppercase tracking-[0.16em] text-bloom-navy/75">Dispensary</p>
                <h2 className="mt-2 text-2xl font-bold leading-tight">
                  <Link
                    href={`/dispensaries/${dispensary.id}`}
                    className="inline-flex min-h-[44px] items-center underline decoration-bloom-ink/30 underline-offset-4 hover:decoration-bloom-ink"
                  >
                    {dispensary.name}
                  </Link>
                </h2>
                <p className="mt-1 text-sm text-bloom-navy/75">{dispensary.location || 'Location not reported'}</p>
              </div>
              {dispensary.active_promotions > 0 && (
                <span className="shrink-0 rounded-full border border-bloom-ink/20 bg-bloom-mustard px-3 py-1 text-xs font-bold">
                  {dispensary.active_promotions} active {dispensary.active_promotions === 1 ? 'offer' : 'offers'}
                </span>
              )}
            </div>

            <div className="mt-5 border-y border-bloom-ink/20 py-4 text-sm">
              <p>{dispensary.hours || 'Hours not reported'}</p>
              <p className="mt-1 text-bloom-navy/75">
                {dispensary.product_count} in-stock {dispensary.product_count === 1 ? 'listing' : 'listings'}
              </p>
            </div>

            <div className="mt-5 flex flex-wrap gap-3">
              <Link href={`/dispensaries/${dispensary.id}`} className="bloom-button-secondary">Explore inventory</Link>
              {destination && (
                <a href={destination} target="_blank" rel="noopener noreferrer" className="bloom-button">
                  Visit website <span aria-hidden="true">↗</span>
                  <span className="sr-only"> — opens in a new tab</span>
                </a>
              )}
            </div>
            {destination && (
              <p className="mt-3 text-xs leading-relaxed text-bloom-navy/75">
                Opens the dispensary site in a new tab. Purchases happen there, not on Mountain Bloom.
              </p>
            )}
          </article>
        )
      })}
    </div>
  )
}
