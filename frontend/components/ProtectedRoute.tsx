'use client'

import { useEffect, useState } from 'react'
import { useRouter, usePathname } from 'next/navigation'
import { authEvents } from '@/lib/api'
import { loginUrlFor } from '@/lib/auth-return'
import { useAuth } from '@/lib/AuthContext'

interface ProtectedRouteProps {
  children: React.ReactNode
}

/**
 * Protected Route wrapper component
 *
 * Ensures only authenticated users can access wrapped content.
 * Redirects to /auth/login if user is not authenticated.
 *
 * Uses the shared AuthContext as the single source of truth for auth state.
 */
export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { user, loading } = useAuth()
  const [isRedirecting, setIsRedirecting] = useState(false)
  const router = useRouter()
  const pathname = usePathname()

  useEffect(() => {
    if (!loading && !user && !isRedirecting) {
      console.log('[ProtectedRoute] No user, redirecting to login')
      setIsRedirecting(true)
      router.push(loginUrlFor(pathname))
    }
  }, [user, loading, pathname, router, isRedirecting])

  // Listen for API auth failures (401 responses)
  useEffect(() => {
    const cleanupAuthEvents = authEvents.onAuthFailure(() => {
      if (!isRedirecting) {
        console.log('[ProtectedRoute] API auth failure, redirecting to login')
        setIsRedirecting(true)
        router.push(loginUrlFor(pathname))
      }
    })

    return () => {
      cleanupAuthEvents()
    }
  }, [pathname, router, isRedirecting])

  if (loading || isRedirecting) {
    return (
      <div className="bloom-page bloom-leaf-field flex min-h-screen items-center justify-center px-5">
        <div className="bloom-panel w-full max-w-lg p-8 text-center" role="status" aria-live="polite">
          <div aria-hidden="true" className="mx-auto h-12 w-12 animate-spin rounded-full border-4 border-bloom-cream border-r-bloom-navy" />
          <p className="mt-5 font-bold">{isRedirecting ? 'Taking you to sign in…' : 'Checking your account…'}</p>
        </div>
      </div>
    )
  }

  return user ? <>{children}</> : null
}
