export interface StoreHealth {
  scraper_id: string
  scraper_name: string
  scheduled: boolean
  state: 'healthy' | 'failed' | 'late' | 'off'
  total_runs_7d: number
  failed_runs_7d: number
  avg_duration_seconds: number | null
  avg_products_7d: number | null
  last_run_at: string | null
  last_success_at: string | null
  last_products_found: number | null
  recent_statuses: string[]
}

export interface ScraperRun {
  id: string
  scraper_id: string
  scraper_name: string
  started_at: string
  duration_seconds: number | null
  status: string
  products_found: number
  products_processed: number
  error_message: string | null
}
