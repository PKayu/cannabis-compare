'use client'

import Image from 'next/image'
import Link from 'next/link'
import { Suspense, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { sanitizeReturnUrl } from '@/lib/auth-return'
import { BRAND_NAME } from '@/lib/brand'
import { supabase } from '@/lib/supabase'

function LoginForm() {
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [messageType, setMessageType] = useState<'success' | 'error'>('success')
  const searchParams = useSearchParams()
  const returnUrl = sanitizeReturnUrl(searchParams.get('returnUrl'))
  const hasReturnIntent = returnUrl !== '/'

  const callbackUrl = () => `${window.location.origin}/auth/callback?returnUrl=${encodeURIComponent(returnUrl)}`

  const handleMagicLink = async (event: React.FormEvent) => {
    event.preventDefault()
    if (loading) return
    setLoading(true)
    setMessage('')

    try {
      const { error } = await supabase.auth.signInWithOtp({
        email,
        options: { emailRedirectTo: callbackUrl() },
      })
      if (error) throw error
      setMessage('Check your email for the sign-in link. This page can stay open while you switch to your inbox.')
      setMessageType('success')
      setEmail('')
    } catch (error: any) {
      setMessage(error.message || 'The sign-in link could not be sent. Please try again.')
      setMessageType('error')
    } finally {
      setLoading(false)
    }
  }

  const handleGoogleOAuth = async () => {
    setLoading(true)
    setMessage('')
    try {
      const { error } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: { redirectTo: callbackUrl() },
      })
      if (error) throw error
    } catch (error: any) {
      setMessage(error.message || 'Google sign-in could not start. Please try again.')
      setMessageType('error')
      setLoading(false)
    }
  }

  return (
    <div className="bloom-page bloom-leaf-field min-h-screen">
      <div className="bloom-container grid min-h-[calc(100vh-5rem)] items-center gap-8 py-8 lg:grid-cols-[minmax(0,0.9fr)_minmax(24rem,0.7fr)] lg:py-12">
        <section className="relative hidden min-h-[38rem] overflow-hidden rounded-[3rem] border border-bloom-cream/30 shadow-[5px_5px_0_#102A32] lg:block" aria-label="Welcome to Mountain Bloom">
          <Image src="/images/mountain-bloom/groovy-hero.jpg" alt="" aria-hidden="true" fill priority unoptimized sizes="50vw" className="object-cover" />
          <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-t from-bloom-navy/95 via-bloom-navy/20 to-transparent" />
          <div className="absolute inset-x-0 bottom-0 p-10">
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-bloom-mustard">A clear path back</p>
            <h1 className="bloom-title mt-3 max-w-xl text-6xl">Save the comparison, not the guesswork.</h1>
            <p className="mt-4 max-w-lg leading-relaxed text-bloom-cream/90">Sign in to keep products together and manage supported stock and price-drop alerts.</p>
          </div>
        </section>

        <section className="bloom-panel mx-auto w-full max-w-lg p-6 sm:p-9" aria-labelledby="sign-in-title">
          <Link href="/" className="text-sm font-bold underline decoration-2 underline-offset-4 hover:text-bloom-cream">← Back to {BRAND_NAME}</Link>
          <p className="mt-8 text-xs font-bold uppercase tracking-[0.18em] text-bloom-navy/75">Your account</p>
          <h1 id="sign-in-title" className="bloom-title mt-2 text-5xl">Sign in</h1>
          <p className="mt-3 text-sm leading-relaxed text-bloom-navy/80">
            {hasReturnIntent
              ? 'After sign in, you will return to the page where you started so you can continue.'
              : 'Use a magic link or Google to reach your saved products and notification settings.'}
          </p>

          {message && (
            <div
              role={messageType === 'error' ? 'alert' : 'status'}
              aria-live="polite"
              className={`mt-6 rounded-[1.25rem] border p-4 text-sm font-bold ${messageType === 'success'
                ? 'border-bloom-navy bg-bloom-cream text-bloom-navy'
                : 'border-bloom-error bg-bloom-cream text-bloom-error'}`}
            >
              {message}
            </div>
          )}

          <form onSubmit={handleMagicLink} className="mt-7 space-y-4">
            <div>
              <label htmlFor="email" className="mb-2 block text-sm font-bold">Email address</label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@example.com"
                className="min-h-[48px] w-full rounded-full border border-bloom-ink bg-bloom-cream px-4 py-2 text-base focus:outline-none focus:ring-2 focus:ring-bloom-navy"
                required
                disabled={loading}
              />
            </div>
            <button type="submit" disabled={loading || !email} className="bloom-button w-full">
              {loading ? 'Sending sign-in link…' : 'Email me a sign-in link'}
            </button>
          </form>

          <div className="my-6 flex items-center gap-3" aria-hidden="true">
            <span className="h-px flex-1 bg-bloom-ink/30" />
            <span className="text-xs font-bold uppercase tracking-wider text-bloom-muted">or</span>
            <span className="h-px flex-1 bg-bloom-ink/30" />
          </div>

          <button type="button" onClick={() => void handleGoogleOAuth()} disabled={loading} className="bloom-button-secondary w-full">
            <svg className="h-5 w-5" viewBox="0 0 24 24" aria-hidden="true">
              <path fill="currentColor" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
              <path fill="currentColor" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
              <path fill="currentColor" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" />
              <path fill="currentColor" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" />
            </svg>
            Continue with Google
          </button>

          <p className="mt-7 text-center text-xs leading-relaxed text-bloom-navy/75">
            By signing in, you agree to our <Link href="/terms" className="font-bold underline">Terms</Link> and <Link href="/privacy" className="font-bold underline">Privacy Policy</Link>.
          </p>
          <p className="mt-4 rounded-[1.25rem] bg-bloom-blue p-4 text-center text-xs leading-relaxed text-bloom-cream">
            Accounts are for Utah medical cannabis cardholders 21+. {BRAND_NAME} does not sell cannabis.
          </p>
        </section>
      </div>
    </div>
  )
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="bloom-page bloom-leaf-field min-h-screen" role="status" aria-label="Loading sign in" />}>
      <LoginForm />
    </Suspense>
  )
}
