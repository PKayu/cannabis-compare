/**
 * The Review card lists other products that the same brand or name fix
 * would change, and Save & Activate fixes the ticked ones too.
 */
import React from 'react'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { BulkFixPreview, cleanedMessage } from '../BulkFixPreview'

const bulkMatches = jest.fn()
jest.mock('@/lib/api', () => ({
  api: { admin: { flags: { bulkMatches: (...args: unknown[]) => bulkMatches(...args) } } },
}))

const matches = {
  brand: [
    { product_id: 'p1', name: 'Pure Plan Flower KUSH MINTS', brand: 'Unknown', is_active: true, pending_flag_id: null },
    { product_id: 'p2', name: 'Pure Plan Flower YAHEMI', brand: 'Unknown', is_active: false, pending_flag_id: 'f2' },
  ],
  name: [],
  total: 2,
}

function renderPreview(props: Partial<React.ComponentProps<typeof BulkFixPreview>> = {}) {
  const onSelectionChange = jest.fn()
  render(
    <BulkFixPreview
      flagId="flag-1"
      name="Pure Plan Flower GEMINI"
      brandName="Pure Plan"
      originalName="Pure Plan Flower GEMINI"
      originalBrand="Unknown"
      onSelectionChange={onSelectionChange}
      debounceMs={0}
      {...props}
    />,
  )
  return onSelectionChange
}

describe('BulkFixPreview', () => {
  beforeEach(() => bulkMatches.mockReset())

  it('asks about the edited brand only and ticks every match to start', async () => {
    bulkMatches.mockResolvedValue({ data: matches })
    const onSelectionChange = renderPreview()

    expect(await screen.findByText(/also fix 2 of 2 other products/)).toBeInTheDocument()
    expect(screen.getByText(/1 waiting in this list/)).toBeInTheDocument()
    expect(bulkMatches).toHaveBeenCalledWith('flag-1', { brand_name: 'Pure Plan' })
    await waitFor(() => expect(onSelectionChange).toHaveBeenLastCalledWith(['p1', 'p2']))
  })

  it('leaves out a product the admin unticks', async () => {
    bulkMatches.mockResolvedValue({ data: matches })
    const onSelectionChange = renderPreview()

    fireEvent.click(await screen.findByText('Show list'))
    fireEvent.click(screen.getByLabelText(/KUSH MINTS/))

    await waitFor(() => expect(onSelectionChange).toHaveBeenLastCalledWith(['p2']))
    expect(screen.getByText(/also fix 1 of 2 other products/)).toBeInTheDocument()
  })

  it('asks nothing when neither brand nor name was edited', () => {
    const onSelectionChange = renderPreview({ brandName: 'Unknown' })
    expect(bulkMatches).not.toHaveBeenCalled()
    expect(screen.queryByTestId('bulk-fix-preview')).not.toBeInTheDocument()
    expect(onSelectionChange).toHaveBeenLastCalledWith([])
  })

  it('shows nothing when no other product matches', async () => {
    bulkMatches.mockResolvedValue({ data: { brand: [], name: [], total: 0 } })
    renderPreview()
    await waitFor(() => expect(bulkMatches).toHaveBeenCalled())
    await waitFor(() => expect(screen.queryByRole('status')).not.toBeInTheDocument())
    expect(screen.queryByTestId('bulk-fix-preview')).not.toBeInTheDocument()
  })

  it('says only this product will be fixed when the check fails', async () => {
    bulkMatches.mockRejectedValue(new Error('offline'))
    renderPreview()
    expect(await screen.findByText(/Saving fixes only this product/)).toBeInTheDocument()
  })
})

describe('cleanedMessage', () => {
  it('says only this product changed when nothing else matched', () => {
    expect(cleanedMessage('Flower GEMINI', 0, 0)).toBe(
      'Saved "Flower GEMINI" and made it visible to shoppers. Only this product changed.',
    )
  })

  it('counts the other products and the ones that left the list', () => {
    expect(cleanedMessage(undefined, 3, 1)).toBe(
      'Saved and made it visible to shoppers. The same fix was also saved on 3 other products.' +
        ' 1 of them was waiting in this list and is now live too.',
    )
  })
})
