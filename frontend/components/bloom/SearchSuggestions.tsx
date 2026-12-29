import Link from 'next/link'

const searches = ['gummies', 'live rosin', 'cartridge', 'tincture', 'blue dream']

export default function SearchSuggestions({ className = '' }: { className?: string }) {
  return <nav aria-label="Example searches" className={`flex flex-wrap gap-2 ${className}`}>
    {searches.map(term => <Link key={term} href={`/products/search?q=${encodeURIComponent(term)}`} className="inline-flex min-h-[44px] items-center rounded-full border border-current px-4 text-sm font-bold underline-offset-4 hover:underline">{term}</Link>)}
  </nav>
}
