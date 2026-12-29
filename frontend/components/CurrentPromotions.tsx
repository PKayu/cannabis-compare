import type { Promotion } from '@/lib/dispensary-contracts'
import { money } from '@/lib/product-contracts'

const days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

function scheduleLabel(pattern: string | null) {
  if (!pattern) return null
  const value = pattern.toLowerCase()
  if (value === 'weekly') return 'Every week'
  if (value === 'daily') return 'Every day'
  if (value === 'monthly') return 'Monthly'
  const day = days.find((candidate) => value.includes(candidate.toLowerCase()))
  return day ? `Every ${day}` : pattern
}

function endDateLabel(value: string | null) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
}

export default function CurrentPromotions({ promotions }: { promotions: Promotion[] }) {
  if (!promotions.length) {
    return <p className="text-bloom-navy/75">No active offers are reported right now.</p>
  }

  return (
    <div className="grid gap-4 md:grid-cols-2">
      {promotions.map((promotion) => {
        const schedule = scheduleLabel(promotion.recurring_pattern)
        const endDate = endDateLabel(promotion.end_date)

        return (
          <article
            key={promotion.id}
            className="rounded-[1.5rem] border border-bloom-ink/20 bg-bloom-mustard p-5 shadow-[3px_3px_0_#102A32]"
          >
            <p className="text-xs font-bold uppercase tracking-wider">Current dispensary offer</p>
            <h3 className="mt-2 text-xl font-bold">{promotion.title}</h3>
            {promotion.description && <p className="mt-2 text-sm leading-relaxed">{promotion.description}</p>}
            <div className="mt-4 flex flex-wrap gap-2 text-sm font-bold">
              {promotion.discount_percentage != null && (
                <span className="rounded-full border border-bloom-ink/20 bg-bloom-cream px-3 py-1">
                  {promotion.discount_percentage}% off
                </span>
              )}
              {promotion.discount_amount != null && promotion.discount_percentage == null && (
                <span className="rounded-full border border-bloom-ink/20 bg-bloom-cream px-3 py-1">
                  {money(promotion.discount_amount)} off
                </span>
              )}
              {schedule && <span className="rounded-full border border-bloom-ink/20 bg-bloom-cream px-3 py-1">{schedule}</span>}
              {endDate && <span className="rounded-full border border-bloom-ink/20 bg-bloom-cream px-3 py-1">Ends {endDate}</span>}
            </div>
            <p className="mt-4 text-xs leading-relaxed text-bloom-navy/80">
              Offer eligibility and final price are set by the dispensary. Confirm details there.
            </p>
          </article>
        )
      })}
    </div>
  )
}
