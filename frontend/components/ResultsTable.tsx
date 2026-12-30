import Link from 'next/link'
import { ProductThumb } from '@/components/bloom/ProductArtwork'
import { money, potency, type SearchProduct } from '@/lib/product-contracts'

export default function ResultsTable({ products, returnTo = '/products/search' }: { products: SearchProduct[]; returnTo?: string }) {
  return <ul className="grid min-w-0 gap-5 md:grid-cols-2" aria-label="Product results">
    {products.map(product => {
      const href = `/products/${product.id}?returnTo=${encodeURIComponent(returnTo)}`
      const sizes = product.available_weights ?? []
      return <li key={product.id} className="bloom-card flex min-w-0 flex-col p-4 transition-transform duration-200 hover:-translate-y-1 hover:shadow-[6px_6px_0_#102A32] sm:p-5" data-testid="product-card">
        <div className="flex gap-4">
          <ProductThumb type={product.type} />
          <div className="min-w-0">
            <p className="text-xs font-bold uppercase tracking-[0.14em] text-bloom-ink/85">{product.type}</p>
            <h3 className="text-lg font-bold leading-snug"><Link className="inline-flex min-h-[44px] items-center underline-offset-4 hover:underline" href={href}>{product.name}</Link></h3>
            <p className="text-sm text-bloom-ink/85">{product.brand ?? 'Brand not reported'}</p>
          </div>
        </div>
        <dl className="mb-4 mt-4 grid grid-cols-3 gap-3 border-t border-bloom-ink/20 pt-3 text-sm">
          <div><dt className="text-bloom-ink/85">THC</dt><dd className="font-bold tabular-nums">{potency(product.thc)}</dd></div>
          <div><dt className="text-bloom-ink/85">CBD</dt><dd className="font-bold tabular-nums">{potency(product.cbd)}</dd></div>
          <div className="min-w-0"><dt className="text-bloom-ink/85">{sizes.length > 1 ? 'Sizes' : 'Size'}</dt><dd className="font-bold tabular-nums">{sizes.length ? sizes.join(' · ') : 'Not reported'}</dd></div>
        </dl>
        <div className="mt-auto flex flex-wrap items-end justify-between gap-3 border-t border-bloom-ink/20 pt-4">
          <div>
            <p className="text-2xl font-bold leading-tight tabular-nums">{money(product.min_price)}{product.min_price !== product.max_price && <span className="text-lg"> – {money(product.max_price)}</span>}</p>
            {product.price_per_gram != null && <p className="text-sm font-bold tabular-nums">{money(product.price_per_gram)} per gram{sizes.length > 1 && product.price_per_gram_size ? ` for ${product.price_per_gram_size}g` : ''}</p>}
            <p className="text-sm text-bloom-ink/85">{product.dispensary_count} {product.dispensary_count === 1 ? 'dispensary' : 'dispensaries'}{sizes.length > 1 && ', all sizes'}</p>
          </div>
          <Link href={href} className="bloom-button">See prices<span className="sr-only"> for {product.name}</span> <span aria-hidden="true">→</span></Link>
        </div>
      </li>
    })}
  </ul>
}
