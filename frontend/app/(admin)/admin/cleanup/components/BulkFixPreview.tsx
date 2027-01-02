'use client'

import React, { useEffect, useRef, useState } from 'react'
import { api } from '@/lib/api'

export interface BulkMatch {
  product_id: string
  name: string
  brand: string | null
  is_active: boolean
  pending_flag_id: string | null
}

interface BulkMatchesResponse {
  brand: BulkMatch[]
  name: BulkMatch[]
  total: number
}

interface BulkFixPreviewProps {
  flagId: string
  /** What the admin has typed now */
  name: string
  brandName: string
  /** What the scraper saved, to tell whether anything was edited */
  originalName: string
  originalBrand: string
  /** Called with the ticked product ids whenever they change */
  onSelectionChange: (productIds: string[]) => void
  /** Wait this long after typing stops before asking the server (ms) */
  debounceMs?: number
}

const same = (a: string, b: string) =>
  a.trim().replace(/\s+/g, ' ').toLowerCase() === b.trim().replace(/\s+/g, ' ').toLowerCase()

/**
 * Lists the other products the brand or name fix on this card would also
 * change, each with a tick box (all ticked to start). Shows nothing when
 * the fix matches no other product.
 */
export function BulkFixPreview({
  flagId, name, brandName, originalName, originalBrand, onSelectionChange, debounceMs = 400,
}: BulkFixPreviewProps) {
  const [matches, setMatches] = useState<BulkMatch[]>([])
  const [reasons, setReasons] = useState<Record<string, string>>({})
  const [unticked, setUnticked] = useState<Set<string>>(new Set())
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const requestId = useRef(0)

  const brandEdited = !!brandName.trim() && !same(brandName, originalBrand)
  const nameEdited = !!name.trim() && !same(name, originalName)

  useEffect(() => {
    if (!brandEdited && !nameEdited) {
      setMatches([])
      setFailed(false)
      setLoading(false)
      return
    }
    const id = ++requestId.current
    setLoading(true)
    const timer = setTimeout(async () => {
      try {
        const res = await api.admin.flags.bulkMatches(flagId, {
          ...(nameEdited ? { name } : {}),
          ...(brandEdited ? { brand_name: brandName } : {}),
        })
        if (id !== requestId.current) return
        const data: BulkMatchesResponse = res.data
        const why: Record<string, string> = {}
        const byId = new Map<string, BulkMatch>()
        for (const m of data.brand || []) {
          byId.set(m.product_id, m)
          why[m.product_id] = 'brand'
        }
        for (const m of data.name || []) {
          byId.set(m.product_id, m)
          why[m.product_id] = why[m.product_id] ? 'brand and name' : 'name'
        }
        setMatches(Array.from(byId.values()))
        setReasons(why)
        setFailed(false)
      } catch {
        if (id !== requestId.current) return
        setMatches([])
        setFailed(true)
      } finally {
        if (id === requestId.current) setLoading(false)
      }
    }, debounceMs)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flagId, name, brandName, brandEdited, nameEdited, debounceMs])

  // Start every new list fully ticked
  useEffect(() => {
    setUnticked(new Set())
  }, [matches])

  useEffect(() => {
    onSelectionChange(matches.filter(m => !unticked.has(m.product_id)).map(m => m.product_id))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [matches, unticked])

  if (!brandEdited && !nameEdited) return null

  if (failed) {
    return (
      <p className="mb-4 text-xs text-gray-500" role="status">
        Couldn&apos;t check for other products with the same problem. Saving fixes only this product.
      </p>
    )
  }

  if (loading && matches.length === 0) {
    return <p className="mb-4 text-xs text-gray-400" role="status">Looking for other products with the same problem…</p>
  }

  if (matches.length === 0) return null

  const ticked = matches.length - unticked.size
  const waiting = matches.filter(m => m.pending_flag_id && !unticked.has(m.product_id)).length

  const toggle = (id: string) => {
    setUnticked(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  return (
    <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm" data-testid="bulk-fix-preview">
      <div className="flex items-center justify-between gap-2">
        <p className="font-medium text-amber-900">
          Save &amp; Activate will also fix {ticked} of {matches.length} other product{matches.length === 1 ? '' : 's'} with the same problem
          {waiting > 0 && ` (${waiting} waiting in this list)`}.
        </p>
        <button
          type="button"
          onClick={() => setExpanded(e => !e)}
          className="shrink-0 text-xs text-amber-800 underline"
        >
          {expanded ? 'Hide list' : 'Show list'}
        </button>
      </div>
      {expanded && (
        <ul className="mt-2 max-h-60 space-y-1 overflow-y-auto">
          {matches.map(m => (
            <li key={m.product_id} className="flex items-start gap-2">
              <input
                type="checkbox"
                id={`bulk-${flagId}-${m.product_id}`}
                checked={!unticked.has(m.product_id)}
                onChange={() => toggle(m.product_id)}
                className="mt-0.5"
              />
              <label htmlFor={`bulk-${flagId}-${m.product_id}`} className="text-gray-800">
                {m.name}
                <span className="ml-1 text-xs text-gray-500">
                  ({m.brand || 'no brand'} · same {reasons[m.product_id]} ·{' '}
                  {m.pending_flag_id ? 'waiting for review, goes live' : m.is_active ? 'live' : 'hidden'})
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * Toast after Save & Activate: what was saved and how many other products
 * the same fix changed.
 */
export function cleanedMessage(name: string | undefined, alsoFixed: number, resolved: number): string {
  const saved = `Saved${name ? ` "${name}"` : ''} and made it visible to shoppers.`
  if (alsoFixed === 0) return `${saved} Only this product changed.`
  const others = `${alsoFixed} other product${alsoFixed === 1 ? '' : 's'}`
  const fromList = resolved > 0
    ? ` ${resolved} of them ${resolved === 1 ? 'was' : 'were'} waiting in this list and ${resolved === 1 ? 'is' : 'are'} now live too.`
    : ''
  return `${saved} The same fix was also saved on ${others}.${fromList}`
}
