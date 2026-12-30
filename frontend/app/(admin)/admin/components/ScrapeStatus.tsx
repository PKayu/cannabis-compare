import React from 'react'

const SCRAPE_WORKFLOW_URL = 'https://github.com/PKayu/cannabis-compare/actions/workflows/scrape.yml'

const BADGES: Record<string, string> = {
  success: 'bg-green-100 text-green-800',
  healthy: 'bg-green-100 text-green-800',
  error: 'bg-red-100 text-red-800',
  failed: 'bg-red-100 text-red-800',
  warning: 'bg-yellow-100 text-yellow-800',
  late: 'bg-yellow-100 text-yellow-800',
  running: 'bg-blue-100 text-blue-800',
}

const DOTS: Record<string, string> = {
  success: 'bg-green-500',
  error: 'bg-red-500',
  warning: 'bg-yellow-500',
  running: 'bg-blue-500',
}

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${BADGES[status] ?? 'bg-gray-100 text-gray-700'}`}>
      {status}
    </span>
  )
}

/** The latest scrapes as colored dots, oldest on the left. */
export function RecentDots({ statuses }: { statuses: string[] }) {
  return (
    <div className="flex gap-1" role="img" aria-label={`Latest scrapes, newest first: ${statuses.join(', ') || 'none'}`}>
      {[...statuses].reverse().map((status, i) => (
        <span key={i} title={status} className={`w-3 h-3 rounded-full ${DOTS[status] ?? 'bg-gray-300'}`} />
      ))}
    </div>
  )
}

export function ScrapeLink() {
  return (
    <a
      href={SCRAPE_WORKFLOW_URL}
      target="_blank"
      rel="noopener noreferrer"
      className="px-4 py-2 bg-cannabis-600 text-white rounded-lg text-sm font-medium hover:bg-cannabis-700"
    >
      Start a scrape on GitHub ↗
    </a>
  )
}

/** "3h ago", for a UTC timestamp from the API. */
export function timeAgo(iso: string | null): string {
  if (!iso) return 'never'
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.round(minutes / 60)
  return hours < 48 ? `${hours}h ago` : `${Math.round(hours / 24)}d ago`
}
