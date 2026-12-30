'use client'

import React, { useCallback, useEffect, useState } from 'react'
import { api } from '@/lib/api'
import { RecentDots, ScrapeLink, StatusBadge, timeAgo } from '../components/ScrapeStatus'
import { ScraperRun, StoreHealth } from '../components/types'

const CARD_COLORS: Record<StoreHealth['state'], string> = {
  healthy: 'border-green-300 bg-green-50',
  late: 'border-yellow-300 bg-yellow-50',
  failed: 'border-red-300 bg-red-50',
  off: 'border-gray-300 bg-gray-50',
}

export default function StoresPage() {
  const [stores, setStores] = useState<StoreHealth[]>([])
  const [runs, setRuns] = useState<ScraperRun[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      const [healthRes, runsRes] = await Promise.all([
        api.admin.scrapers.health(),
        api.admin.scrapers.runs({ limit: 50, ...(selected ? { scraper_id: selected } : {}) }),
      ])
      setStores(healthRes.data)
      setRuns(runsRes.data)
      setError(null)
    } catch (err: any) {
      const status = err?.response?.status
      setError(
        status === 401 || status === 403
          ? 'Sign in as an admin to see store data.'
          : 'Could not load store data. Reload the page to try again.'
      )
    } finally {
      setLoading(false)
    }
  }, [selected])

  useEffect(() => {
    load()
  }, [load])

  if (loading) {
    return <div className="text-gray-500 py-12 text-center">Loading stores...</div>
  }

  const selectedName = stores.find((s) => s.scraper_id === selected)?.scraper_name

  return (
    <div>
      {error && (
        <div className="mb-4 bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg">{error}</div>
      )}

      <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Stores</h2>
          <p className="text-gray-600 text-sm mt-1">
            GitHub scrapes the scheduled stores four times a day. To start one yourself, open the link and choose &quot;Run workflow&quot;.
          </p>
        </div>
        <ScrapeLink />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-8">
        {stores.map((s) => (
          <div key={s.scraper_id} className={`rounded-lg border p-4 ${CARD_COLORS[s.state]}`}>
            <div className="flex justify-between items-start gap-2 mb-3">
              <div>
                <h3 className="font-semibold text-gray-900">{s.scraper_name}</h3>
                <p className="text-xs text-gray-500">{s.scraper_id}</p>
              </div>
              <StatusBadge status={s.state} />
            </div>
            {s.scheduled ? (
              <>
                <div className="grid grid-cols-3 gap-2 text-sm mb-3">
                  <Stat label="Products" value={s.last_products_found ?? '-'} note={s.avg_products_7d != null ? `usually ${s.avg_products_7d}` : undefined} />
                  <Stat label="Failed (7d)" value={`${s.failed_runs_7d} of ${s.total_runs_7d}`} />
                  <Stat label="Avg time" value={s.avg_duration_seconds != null ? `${Math.round(s.avg_duration_seconds)}s` : '-'} />
                </div>
                <div className="flex items-center justify-between gap-2 mb-3 text-xs text-gray-600">
                  <span title={s.last_success_at ? new Date(s.last_success_at).toLocaleString() : undefined}>
                    Last success {timeAgo(s.last_success_at)}
                  </span>
                  <RecentDots statuses={s.recent_statuses} />
                </div>
              </>
            ) : (
              <p className="text-sm text-gray-600 mb-3">Not on the schedule.</p>
            )}
            <button
              onClick={() => setSelected(selected === s.scraper_id ? null : s.scraper_id)}
              className={`w-full px-3 py-1.5 rounded text-sm font-medium border ${
                selected === s.scraper_id
                  ? 'bg-gray-800 text-white border-gray-800'
                  : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
              }`}
            >
              {selected === s.scraper_id ? 'Show all stores' : 'View history'}
            </button>
          </div>
        ))}
      </div>

      <h2 className="text-lg font-semibold text-gray-900 mb-3">
        History{selectedName && `: ${selectedName}`}
      </h2>
      {runs.length === 0 ? (
        <div className="bg-white rounded-lg border p-6 text-center text-gray-500">No scrapes recorded.</div>
      ) : (
        <div className="bg-white rounded-lg border overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b">
              <tr>
                {['Store', 'Started', 'Duration', 'Status', 'Found', 'Saved', 'Error'].map((h) => (
                  <th key={h} className="text-left px-4 py-2 font-medium text-gray-700">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {runs.map((run) => (
                <tr key={run.id} className="hover:bg-gray-50">
                  <td className="px-4 py-2 font-medium">{run.scraper_name}</td>
                  <td className="px-4 py-2 text-gray-600">{new Date(run.started_at).toLocaleString()}</td>
                  <td className="px-4 py-2 text-gray-600">
                    {run.duration_seconds ? `${Math.round(run.duration_seconds)}s` : '-'}
                  </td>
                  <td className="px-4 py-2"><StatusBadge status={run.status} /></td>
                  <td className="px-4 py-2">{run.products_found}</td>
                  <td className="px-4 py-2">{run.products_processed}</td>
                  <td className="px-4 py-2 text-red-600 text-xs max-w-xs truncate" title={run.error_message ?? undefined}>
                    {run.error_message ?? '-'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function Stat({ label, value, note }: { label: string; value: string | number; note?: string }) {
  return (
    <div>
      <p className="text-gray-500">{label}</p>
      <p className="font-medium">{value}</p>
      {note && <p className="text-xs text-gray-500">{note}</p>}
    </div>
  )
}
