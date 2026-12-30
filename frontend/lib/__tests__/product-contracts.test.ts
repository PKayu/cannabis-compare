import { soldOut, startingGroup, type ProductOffer, type WeightGroup } from '../product-contracts'

const size = (variant_id: string, ...stock: boolean[]): WeightGroup => ({
  variant_id, weight: variant_id, weight_grams: null,
  prices: stock.map(in_stock => ({ in_stock }) as ProductOffer),
})

describe('package sizes', () => {
  const groups = [size('1g', false, false), size('3.5g', false, true), size('7g', true)]

  it('opens with the size that was asked for, even when sold out', () => {
    expect(startingGroup(groups, '7g')?.variant_id).toBe('7g')
    expect(startingGroup(groups, '1g')?.variant_id).toBe('1g')
  })

  it('otherwise opens with the first size in stock', () => {
    expect(startingGroup(groups, 'product')?.variant_id).toBe('3.5g')
    expect(startingGroup(groups.slice(0, 1), 'product')?.variant_id).toBe('1g')
    expect(startingGroup([], 'product')).toBeUndefined()
  })

  it('does not call a size without prices sold out', () => {
    expect(groups.map(soldOut)).toEqual([true, false, false])
    expect(soldOut(size('14g'))).toBe(false)
  })
})
