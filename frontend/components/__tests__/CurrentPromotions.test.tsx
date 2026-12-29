import { render, screen } from '@testing-library/react'
import CurrentPromotions from '../CurrentPromotions'

describe('CurrentPromotions', () => {
  it('labels a promotion as dispensary-level and preserves qualification language', () => {
    render(<CurrentPromotions promotions={[{ id: 'promo', title: 'Friday special', description: null, discount_percentage: 10, discount_amount: null, recurring_pattern: 'friday', start_date: '2026-09-01T00:00:00Z', end_date: null }]} />)
    expect(screen.getByText('Current dispensary offer')).toBeInTheDocument()
    expect(screen.getByText('Every Friday')).toBeInTheDocument()
    expect(screen.getByText(/eligibility and final price are set by the dispensary/i)).toBeInTheDocument()
  })

  it('does not invent promotions for an empty response', () => {
    render(<CurrentPromotions promotions={[]} />)
    expect(screen.getByText('No active offers are reported right now.')).toBeInTheDocument()
  })
})
