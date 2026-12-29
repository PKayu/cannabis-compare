import { storePendingSave, takePendingSave } from '../pending-auth-action'

describe('pending authenticated actions', () => {
  beforeEach(() => { localStorage.clear(); sessionStorage.clear() })

  it('replays a matching save once', () => {
    storePendingSave('product-1', '/products/product-1?returnTo=%2Fproducts%2Fsearch', 15)
    expect(takePendingSave('product-1', '/products/product-1?returnTo=%2Fproducts%2Fsearch')).toMatchObject({ type: 'save-product', productId: 'product-1', threshold: 15 })
    expect(takePendingSave('product-1')).toBeNull()
  })

  it('survives a magic link that opens in a new tab', () => {
    storePendingSave('product-1', '/products/product-1', 10)
    sessionStorage.clear() // a new tab starts with an empty session store
    expect(takePendingSave('product-1')).toMatchObject({ productId: 'product-1' })
  })

  it('keeps the save when another tab shows a different product', () => {
    storePendingSave('product-1', '/products/product-1', 10)
    expect(takePendingSave('product-2')).toBeNull()
    expect(takePendingSave('product-1')).toMatchObject({ productId: 'product-1' })
  })

  it('ignores an unreadable entry', () => {
    localStorage.setItem('mountain-bloom:pending-auth-action', '{')
    expect(takePendingSave('product-1')).toBeNull()
  })

  it('rejects an unsafe return path', () => {
    storePendingSave('product-1', '//example.com', 10)
    expect(takePendingSave('product-1')).toBeNull()
  })

  it('rejects an expired action', () => {
    jest.spyOn(Date, 'now').mockReturnValueOnce(1_000).mockReturnValueOnce(31 * 60 * 1000 + 1_000)
    storePendingSave('product-1', '/products/product-1', 10)
    expect(takePendingSave('product-1')).toBeNull()
    jest.restoreAllMocks()
  })

  it('rejects a return-page mismatch and invalid thresholds', () => {
    storePendingSave('product-1', '/products/product-1', 10)
    expect(takePendingSave('product-1', '/products/product-2')).toBeNull()

    storePendingSave('product-1', '/products/product-1', 0)
    expect(takePendingSave('product-1')).toBeNull()
  })
})
