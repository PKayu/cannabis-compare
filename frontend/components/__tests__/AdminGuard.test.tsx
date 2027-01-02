/**
 * The admin pages open only for a signed-in admin.
 */
import React from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import AdminGuard from '../admin/AdminGuard'

const replace = jest.fn()
let mockAuth: { user: { id: string } | null; loading: boolean } = { user: null, loading: false }
const stats = jest.fn()

jest.mock('next/navigation', () => ({
  useRouter: () => ({ replace }),
  usePathname: () => '/admin/cleanup',
}))
jest.mock('@/lib/AuthContext', () => ({ useAuth: () => mockAuth }))
jest.mock('@/lib/api', () => ({ api: { admin: { flags: { stats: () => stats() } } } }))

const page = <AdminGuard><p>Secret admin page</p></AdminGuard>

describe('AdminGuard', () => {
  beforeEach(() => {
    replace.mockReset()
    stats.mockReset()
  })

  it('sends a signed-out visitor to sign in and back to the same admin page', () => {
    mockAuth = { user: null, loading: false }
    render(page)
    expect(replace).toHaveBeenCalledWith('/auth/login?returnUrl=%2Fadmin%2Fcleanup')
    expect(screen.queryByText('Secret admin page')).not.toBeInTheDocument()
  })

  it('shows nothing while the account is still loading', () => {
    mockAuth = { user: null, loading: true }
    render(page)
    expect(replace).not.toHaveBeenCalled()
    expect(screen.queryByText('Secret admin page')).not.toBeInTheDocument()
  })

  it('opens the page once the backend accepts the account as an admin', async () => {
    mockAuth = { user: { id: 'u1' }, loading: false }
    stats.mockResolvedValue({ data: {} })
    render(page)
    expect(await screen.findByText('Secret admin page')).toBeInTheDocument()
  })

  it('keeps the page closed for a signed-in account that is not an admin', async () => {
    mockAuth = { user: { id: 'u1' }, loading: false }
    stats.mockRejectedValue({ response: { status: 403 } })
    render(page)
    expect(await screen.findByText('Admins only')).toBeInTheDocument()
    expect(screen.queryByText('Secret admin page')).not.toBeInTheDocument()
  })

  it('sends an expired sign-in back to sign in', async () => {
    mockAuth = { user: { id: 'u1' }, loading: false }
    stats.mockRejectedValue({ response: { status: 401 } })
    render(page)
    await waitFor(() => expect(replace).toHaveBeenCalledWith('/auth/login?returnUrl=%2Fadmin%2Fcleanup'))
  })

  it('stays closed when the backend cannot be reached', async () => {
    mockAuth = { user: { id: 'u1' }, loading: false }
    stats.mockRejectedValue(new Error('Network Error'))
    render(page)
    expect(await screen.findByText("Can't reach the server")).toBeInTheDocument()
    expect(screen.queryByText('Secret admin page')).not.toBeInTheDocument()
  })
})
