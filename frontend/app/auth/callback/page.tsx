'use client'

import Link from 'next/link'
import { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { loginUrlFor, sanitizeReturnUrl } from '@/lib/auth-return'
import { useAuth } from '@/lib/AuthContext'

function CallbackFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="bloom-page bloom-leaf-field min-h-screen">
      <div className="bloom-container flex min-h-[calc(100vh-5rem)] items-center justify-center py-10">
        <section className="bloom-panel w-full max-w-lg p-7 text-center sm:p-10">
          {children}
        </section>
      </div>
    </div>
  )
}

function CallbackContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { user, loading } = useAuth()
  const [error, setError] = useState<string | null>(null)
  const [hasTimedOut, setHasTimedOut] = useState(false)
  const returnUrl = sanitizeReturnUrl(searchParams.get('returnUrl'))

  useEffect(() => {
    const timeout = setTimeout(() => setHasTimedOut(true), 10000)
    return () => clearTimeout(timeout)
  }, [])

  useEffect(() => {
    if (loading) return
    if (user) {
      router.replace(returnUrl)
    } else if (hasTimedOut) {
      setError('We could not confirm your sign-in. Your return page is still preserved, so you can try again.')
    }
  }, [user, loading, hasTimedOut, router, returnUrl])

  useEffect(() => {
    if (!loading && !user && !hasTimedOut && !error) {
      const grace = setTimeout(() => {
        setError('We could not confirm your sign-in. Your return page is still preserved, so you can try again.')
      }, 2000)
      return () => clearTimeout(grace)
    }
  }, [loading, user, hasTimedOut, error])

  if (error) {
    return (
      <CallbackFrame>
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-bloom-error">Sign-in interrupted</p>
        <h1 className="bloom-title mt-3 text-5xl">Let&apos;s try that again.</h1>
        <p role="alert" className="mx-auto mt-4 max-w-md text-sm leading-relaxed text-bloom-navy/80">{error}</p>
        <div className="mt-7 flex flex-col gap-3 sm:flex-row sm:justify-center">
          <Link href={loginUrlFor(returnUrl)} className="bloom-button">Try signing in again</Link>
          <Link href="/" className="bloom-button-secondary">Back to home</Link>
        </div>
        <p className="mt-7 text-xs leading-relaxed text-bloom-muted">
          If the issue continues, request a new magic link. Older links may have expired or already been used.
        </p>
      </CallbackFrame>
    )
  }

  return (
    <CallbackFrame>
      <div aria-hidden="true" className="mx-auto h-14 w-14 animate-spin rounded-full border-4 border-bloom-cream border-r-bloom-navy" />
      <p className="mt-6 text-xs font-bold uppercase tracking-[0.18em] text-bloom-navy/75">Secure return</p>
      <h1 className="bloom-title mt-2 text-5xl">Finishing sign in…</h1>
      <div role="status" aria-live="polite" className="mt-4">
        <p className="font-bold">Confirming your account</p>
        <p className="mt-2 text-sm text-bloom-navy/75">Keep this page open. You will return automatically when the session is ready.</p>
      </div>
    </CallbackFrame>
  )
}

export default function CallbackPage() {
  return (
    <Suspense fallback={<CallbackFrame><p role="status" className="font-bold">Preparing secure sign in…</p></CallbackFrame>}>
      <CallbackContent />
    </Suspense>
  )
}
