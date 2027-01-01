'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { api } from '@/lib/api'
import { loginUrlFor } from '@/lib/auth-return'
import { useAuth } from '@/lib/AuthContext'

type GuardState = 'checking' | 'allowed' | 'not-admin' | 'unreachable' | 'redirecting'

/**
 * Keeps every admin page behind an admin sign-in.
 *
 * The backend already refuses admin data without an admin token; this stops the
 * pages themselves from showing to anyone who has the link. Signed-out visitors
 * go to sign in and come back to the page they asked for. A signed-in account
 * is checked against an admin-only endpoint, so the answer always matches what
 * the backend will allow.
 */
export default function AdminGuard({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  const router = useRouter()
  const pathname = usePathname() || '/admin'
  const [state, setState] = useState<GuardState>('checking')
  const userId = user?.id

  useEffect(() => {
    if (loading) return
    if (!userId) {
      setState('redirecting')
      router.replace(loginUrlFor(pathname))
      return
    }

    let cancelled = false
    setState('checking')
    api.admin.flags
      .stats()
      .then(() => {
        if (!cancelled) setState('allowed')
      })
      .catch((error) => {
        if (cancelled) return
        const status = error?.response?.status
        if (status === 401) {
          setState('redirecting')
          router.replace(loginUrlFor(pathname))
        } else if (status === 403) {
          setState('not-admin')
        } else {
          setState('unreachable')
        }
      })
    return () => {
      cancelled = true
    }
    // Check once per signed-in account, not on every tab change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, userId])

  if (state === 'allowed') return <>{children}</>

  if (state === 'not-admin') {
    return (
      <GuardMessage title="Admins only">
        This account is signed in but is not an admin.{' '}
        <Link href="/" className="underline">
          Back to the site
        </Link>
      </GuardMessage>
    )
  }

  if (state === 'unreachable') {
    return (
      <GuardMessage title="Can't reach the server">
        The admin check could not reach the backend, so the admin pages stay closed. Try again in a moment.{' '}
        <button type="button" className="underline" onClick={() => window.location.reload()}>
          Reload
        </button>
      </GuardMessage>
    )
  }

  return (
    <div className="min-h-[50vh] flex items-center justify-center text-gray-500" role="status" aria-live="polite">
      {state === 'redirecting' ? 'Taking you to sign in…' : 'Checking your admin access…'}
    </div>
  )
}

function GuardMessage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="min-h-[50vh] flex items-center justify-center px-4">
      <div className="max-w-md bg-white border rounded-lg p-6 text-center" role="alert">
        <h1 className="text-lg font-semibold text-gray-900">{title}</h1>
        <p className="mt-2 text-sm text-gray-600">{children}</p>
      </div>
    </div>
  )
}
