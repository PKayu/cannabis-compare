import { dispensaryDestination, inventoryUpdatedLabel, potencyLabel } from '../dispensary-contracts'

describe('dispensary presentation contracts', () => {
  it('allows only safe external dispensary destinations', () => {
    expect(dispensaryDestination('example.com/store')).toBe('https://example.com/store')
    expect(dispensaryDestination('javascript:alert(1)')).toBeNull()
    expect(dispensaryDestination('/internal-route')).toBeNull()
  })

  it('keeps missing potency and timestamps explicit', () => {
    expect(potencyLabel('THC', null)).toBe('THC not reported')
    expect(potencyLabel('CBD', 1.5)).toBe('CBD 1.5%')
    expect(inventoryUpdatedLabel(null)).toBe('Last checked date not reported')
  })
})
