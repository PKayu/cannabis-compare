'use client'

import React, { useState, useEffect, useCallback, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { api } from '@/lib/api'
import { useAuth } from '@/lib/AuthContext'
import { useToast } from '@/components/Toast'
import { storePendingSave, takePendingSave } from '@/lib/pending-auth-action'

interface WatchlistButtonProps {
  productId: string
  initialWatched?: boolean
}

export default function WatchlistButton({ productId, initialWatched = false }: WatchlistButtonProps) {
  const { user, loading: authLoading } = useAuth()
  const router = useRouter()
  const { showToast } = useToast()
  const [watched, setWatched] = useState(initialWatched)
  const [loading, setLoading] = useState(false)
  const [showConfig, setShowConfig] = useState(false)
  const [threshold, setThreshold] = useState(10)
  const [isBouncing, setIsBouncing] = useState(false)
  const replayed = useRef(false)

  const checkWatchlistStatus = useCallback(async () => {
    try {
      const response = await api.watchlist.check(productId)
      setWatched(response.data.is_watched)
      if (response.data.alert_settings?.price_drop_threshold != null) {
        setThreshold(response.data.alert_settings.price_drop_threshold)
      }
      return response.data.is_watched as boolean
    } catch (error) {
      return false
    }
  }, [productId])

  useEffect(() => {
    if (authLoading) return
    if (!user) { setWatched(false); replayed.current = false; return }
    let active = true
    const initialize = async () => {
      const isWatched = await checkWatchlistStatus()
      if (!active || replayed.current) return
      replayed.current = true
      const currentUrl = window.location.pathname + window.location.search
      const pending = takePendingSave(productId, currentUrl)
      if (!pending || isWatched) return
      setLoading(true)
      try {
        await api.watchlist.add({ product_id: productId, alert_on_stock: true, alert_on_price_drop: true, price_drop_threshold: pending.threshold })
        if (active) { setWatched(true); setThreshold(pending.threshold); showToast('Product saved after sign in.', 'success') }
      } catch (error) {
        if (active) showToast('You are signed in, but the product could not be saved. Try again.', 'info')
      } finally { if (active) setLoading(false) }
    }
    initialize()
    return () => { active = false }
  }, [authLoading, user, productId, checkWatchlistStatus, showToast])

  const handleToggle = async () => {
    if (!user) {
      const currentPath = window.location.pathname + window.location.search
      storePendingSave(productId, currentPath, threshold)
      const returnUrl = encodeURIComponent(currentPath)
      router.push(`/auth/login?returnUrl=${returnUrl}`)
      return
    }
    setLoading(true)

    // Trigger bounce animation
    setIsBouncing(true)
    setTimeout(() => setIsBouncing(false), 300)

    try {
      if (watched) {
        await api.watchlist.remove(productId)
        setWatched(false)
        setShowConfig(false)
        showToast('Removed from watchlist', 'info')
      } else {
        await api.watchlist.add({
          product_id: productId,
          alert_on_stock: true,
          alert_on_price_drop: true,
          price_drop_threshold: threshold
        })
        setWatched(true)
        showToast('Added to your list! ✓', 'success')
      }
    } catch (error: any) {
      if (error.response?.status === 401) {
        if (user) {
          // User is authenticated on frontend but backend rejected the token.
          // Don't redirect to login (creates infinite loop) - show error instead.
          showToast('Authentication error. Please try signing out and back in.', 'info')
        } else {
          const returnUrl = encodeURIComponent(typeof window !== 'undefined' ? window.location.pathname : '/products/search')
          router.push(`/auth/login?returnUrl=${returnUrl}`)
        }
      } else {
        console.error('Failed to toggle watchlist:', error)
        showToast('Failed to update watchlist. Please try again.', 'info')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleThresholdChange = async (newThreshold: number) => {
    const previousThreshold = threshold
    setThreshold(newThreshold)
    if (watched) {
      setLoading(true)
      try {
        await api.watchlist.update(productId, { price_drop_threshold: newThreshold })
        showToast('Price-drop threshold updated.', 'success')
      } catch (error) {
        setThreshold(previousThreshold)
        console.error('Failed to update threshold:', error)
        showToast('Threshold could not be updated. Your previous setting is unchanged.', 'info')
      } finally {
        setLoading(false)
      }
    }
  }

  return (
    <div className="inline-block max-w-full font-bloom">
      <button
        type="button"
        onClick={handleToggle}
        disabled={loading || authLoading}
        aria-pressed={watched}
        className={`inline-flex min-h-[44px] max-w-full items-center gap-2 rounded-full border border-bloom-ink px-5 py-2.5 text-sm font-bold shadow-[3px_3px_0_#102A32] transition-all duration-200 hover:-translate-x-0.5 hover:-translate-y-0.5 hover:shadow-[5px_5px_0_#102A32] active:translate-x-0 active:translate-y-0 active:shadow-none disabled:cursor-not-allowed disabled:opacity-60 ${
          watched
            ? 'bg-bloom-mustard text-bloom-ink hover:bg-bloom-cream'
            : 'bg-bloom-cream text-bloom-ink hover:bg-bloom-orange hover:text-bloom-cream'
        } ${isBouncing ? 'animate-star-bounce' : ''}`}
      >
        <span className="text-xl">{watched ? '★' : '☆'}</span>
        <span className="font-medium">{authLoading ? 'Checking account…' : loading ? 'Updating…' : watched ? 'Saved' : 'Save product'}</span>
      </button>

      {watched && (
        <div className="mt-2">
          <button
            type="button"
            onClick={() => setShowConfig(!showConfig)}
            aria-expanded={showConfig}
            className="min-h-[44px] text-sm font-bold text-bloom-navy underline decoration-2 underline-offset-4 hover:text-bloom-cream"
          >
            {showConfig ? 'Hide' : 'Configure'} alerts
          </button>

          {showConfig && (
            <div className="mt-3 max-w-sm rounded-[1.25rem] border border-bloom-ink/25 bg-bloom-cream p-4 text-bloom-ink shadow-[2px_2px_0_#102A32]">
              <label htmlFor={`watch-threshold-${productId}`} className="mb-2 block text-sm font-bold">
                Price drop alert threshold:
              </label>
              <select
                id={`watch-threshold-${productId}`}
                value={threshold}
                onChange={(e) => handleThresholdChange(Number(e.target.value))}
                disabled={loading}
                className="min-h-[44px] w-full rounded-full border border-bloom-ink bg-white px-4 py-2 font-bold focus:outline-none focus:ring-2 focus:ring-bloom-navy"
              >
                <option value={5}>5% or more</option>
                <option value={10}>10% or more</option>
                <option value={15}>15% or more</option>
                <option value={20}>20% or more</option>
                <option value={25}>25% or more</option>
              </select>
              <p className="mt-2 text-xs text-bloom-muted">
                You&apos;ll get an email when the price drops by this amount or more.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
