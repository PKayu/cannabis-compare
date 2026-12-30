'use client'

import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import Image from 'next/image'
import { api } from '@/lib/api'
import SearchBar from '@/components/SearchBar'
import FilterPanel from '@/components/FilterPanel'
import ResultsTable from '@/components/ResultsTable'
import JourneyState from '@/components/bloom/JourneyState'
import SearchSuggestions from '@/components/bloom/SearchSuggestions'
import { activeFilterCount, canSearch, DEFAULT_FILTERS, filterError, readSearch, searchParams, type SearchFilters } from '@/lib/search-state'
import type { SearchProduct } from '@/lib/product-contracts'

function SearchPageContent() {
  const router = useRouter()
  const url = useSearchParams().toString()
  const { query, filters } = useMemo(() => readSearch(new URLSearchParams(url)), [url])
  const [results, setResults] = useState<SearchProduct[]>([])
  const [state, setState] = useState<'initial' | 'loading' | 'success' | 'error'>('initial')
  const [retry, setRetry] = useState(0)
  const [total, setTotal] = useState(0)
  // Rows the server has sent, which can include repeats that are not shown
  const [received, setReceived] = useState(0)
  const [more, setMore] = useState<'idle' | 'loading' | 'error'>('idle')
  const latest = useRef('')
  const [showFilters, setShowFilters] = useState(false)
  const invalidRange = filterError(filters)
  const ready = canSearch(query, filters)
  const allowEmpty = canSearch('', filters)

  useEffect(() => {
    let current = true
    latest.current = url; setMore('idle')
    if (!ready || invalidRange) { setState('initial'); setResults([]); return }
    setState('loading'); setResults([])
    const params = Object.fromEntries(searchParams(query, filters))
    api.products.search(params).then(response => {
      if (current) { setResults(response.data); setReceived(response.data.length); setTotal(Number(response.headers?.['x-total-count']) || response.data.length); setState('success') }
    }).catch(() => { if (current) setState('error') })
    return () => { current = false }
  }, [url, query, filters, ready, invalidRange, retry])

  const showMore = () => {
    setMore('loading')
    api.products.search({ ...Object.fromEntries(searchParams(query, filters)), offset: received }).then(response => {
      if (latest.current !== url) return
      // A scrape between two pages can move a product from one to the other
      const shown = new Set(results.map(product => product.id))
      const next = [...results, ...response.data.filter((product: SearchProduct) => !shown.has(product.id))]
      const nextReceived = received + response.data.length
      const nextTotal = Number(response.headers?.['x-total-count']) || total
      const finished = !response.data.length || nextReceived >= nextTotal
      setResults(next)
      setReceived(nextReceived)
      setTotal(finished ? next.length : nextTotal)
      setMore('idle')
    }).catch(() => { if (latest.current === url) setMore('error') })
  }

  const navigate = (nextQuery: string, nextFilters: SearchFilters) => {
    const next = searchParams(nextQuery, nextFilters).toString()
    if (next === url) setRetry(value => value + 1)
    else router.push(`/products/search${next ? `?${next}` : ''}`, { scroll: false })
  }
  const count = activeFilterCount(filters)

  return <div className="bloom-page bloom-leaf-field pb-16">
    <section className="relative isolate overflow-hidden border-b border-bloom-ink/30 bg-bloom-navy">
      <Image src="/images/mountain-bloom/groovy-van-hero.jpg" alt="" aria-hidden="true" fill priority unoptimized sizes="100vw" className="object-cover object-[center_45%]" />
      <div aria-hidden="true" className="bloom-hero-scrim" />
      <div className="bloom-container relative z-10 py-7 sm:py-9">
        <div className="max-w-2xl">
          <h1 className="bloom-title text-4xl sm:text-5xl">Discover</h1>
          <p className="mb-5 mt-2 text-sm leading-relaxed sm:text-base">Compare package prices across Utah dispensaries.</p>
          <SearchBar initialQuery={query} allowEmpty={allowEmpty} onSearch={next => navigate(next, filters)} />
        </div>
      </div>
    </section>
    <section className="border-b border-bloom-ink/15 bg-bloom-parchment py-7 text-bloom-ink sm:py-9">
      <div className="bloom-container grid gap-7 lg:grid-cols-[17rem_minmax(0,1fr)] lg:items-start lg:gap-9">
        <aside aria-label="Product filters" className="min-w-0">
          <button className="bloom-button-secondary w-full sm:w-auto lg:hidden" aria-controls="search-filters" aria-expanded={showFilters} onClick={() => setShowFilters(value => !value)}>{showFilters ? 'Hide filters' : 'Tune the menu'}{count ? ` (${count} active)` : ''}</button>
          <div id="search-filters" className={`${showFilters ? 'mt-4 block' : 'hidden'} lg:mt-0 lg:block`}><FilterPanel filters={filters} onChange={next => navigate(query, next)} /></div>
        </aside>
        <section aria-labelledby="search-results-title" className="min-w-0">
          <div className="mb-3 flex flex-wrap items-end justify-between gap-3"><h2 id="search-results-title" className="bloom-title text-3xl text-bloom-navy sm:text-4xl">{query ? `Results for \"${query}\"` : ready ? 'Everything that fits' : 'Your discovery starts here'}</h2>{count > 0 && <span className="rounded-full border border-bloom-ink/20 bg-bloom-mustard px-3 py-1 text-sm font-bold text-bloom-ink">{count} active {count === 1 ? 'filter' : 'filters'}</span>}</div>
          {invalidRange ? <JourneyState title="Check your filters" error><p>{invalidRange}</p><button className="bloom-button-secondary mt-4" onClick={() => navigate(query, { ...DEFAULT_FILTERS })}>Reset filters</button></JourneyState> : !ready ? <JourneyState title={query ? 'A little more to go on' : 'What are you looking for?'}><p>{query ? 'Enter at least 2 characters to search.' : 'Search a product name or brand, or pick a product type, dispensary, brand or size in the filters to see everything that fits.'}</p><SearchSuggestions className="mt-5 text-bloom-ink" /></JourneyState> : state === 'loading' ? <JourneyState title="Gathering prices…" busy><p>Checking the latest available listings.</p></JourneyState> : state === 'error' ? <JourneyState title="We couldn’t load your results" error><p>Your search and filters are still here. Try again in a moment.</p><button className="bloom-button mt-5" onClick={() => setRetry(value => value + 1)}>Try again</button></JourneyState> : state === 'success' && results.length === 0 ? <JourneyState title="No matching products"><p>Try a different name or fewer filters.</p>{count > 0 && <button className="bloom-button-secondary mt-5" onClick={() => navigate(query, { ...DEFAULT_FILTERS })}>Clear filters</button>}</JourneyState> : state === 'success' ? <><p role="status" className="text-sm text-bloom-ink/85">{total} {total === 1 ? 'product' : 'products'} found{total > results.length ? ` · Showing ${results.length}` : ''}</p><p className="mb-5 text-sm text-bloom-ink/85">Photos show the product type, not the exact item.</p><ResultsTable products={results} returnTo={`/products/search?${url}`} />{total > results.length && <div className="mt-8 text-center">{more === 'error' && <p role="alert" className="mb-3 text-sm font-bold text-bloom-error">We couldn’t load more. Try again in a moment.</p>}<button type="button" className="bloom-button" disabled={more === 'loading'} onClick={showMore}>{more === 'loading' ? 'Loading…' : 'Show more'}</button></div>}</> : null}
        </section>
      </div>
    </section>
  </div>
}

export default function SearchPage() {
  return <Suspense fallback={<div className="bloom-page p-8"><JourneyState title="Loading search..." busy /></div>}><SearchPageContent /></Suspense>
}
