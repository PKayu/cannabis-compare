import Link from 'next/link'

const searches = [
  ...['gummies', 'live rosin', 'cartridge', 'tincture', 'blue dream'].map(term => ({ label: term, href: `/products/search?q=${encodeURIComponent(term)}` })),
  { label: 'flower by price per gram', href: '/products/search?product_type=flower&sort_by=price_per_gram' },
]

export default function SearchSuggestions({ className = '' }: { className?: string }) {
  return <nav aria-label="Example searches" className={`flex flex-wrap gap-2 ${className}`}>
    {searches.map(({ label, href }) => <Link key={label} href={href} className="inline-flex min-h-[44px] items-center rounded-full border border-current px-4 text-sm font-bold underline-offset-4 hover:underline">{label}</Link>)}
  </nav>
}
