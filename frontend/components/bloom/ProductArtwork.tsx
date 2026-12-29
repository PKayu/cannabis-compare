import Image from 'next/image'

const imagery: Record<string, string> = {
  flower: 'flower', vape: 'vape', vaporizer: 'vape', edible: 'edible', tincture: 'tincture', topical: 'topical',
}
// Drawn on a 24px grid, for types without a photo
const icons: Record<string, string> = {
  concentrate: 'M12 3c3.6 4.6 5.6 7.6 5.6 10.6a5.6 5.6 0 0 1-11.2 0C6.4 10.6 8.4 7.6 12 3Zm-2.4 11a2.6 2.6 0 0 0 2.4 2.6',
  hardware: 'M8.5 7.5h7v11a2 2 0 0 1-2 2h-3a2 2 0 0 1-2-2v-11ZM10.5 7.5v-4h3v4M11 12h2',
}
const otherIcon = 'M4.5 8 12 4l7.5 4v8L12 20l-7.5-4V8Zm0 0L12 12l7.5-4M12 12v8'

const photo = (type: string) => {
  const name = imagery[type.toLowerCase()]
  return name && `/images/mountain-bloom/product-${name}.jpg`
}

function TypeIcon({ type, className }: { type: string; className: string }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className={className}><path d={icons[type.toLowerCase()] ?? otherIcon} /></svg>
}

/** Small decorative picture of a product type. The page must say it is not the exact product. */
export function ProductThumb({ type }: { type: string }) {
  const src = photo(type)
  return <div className="relative flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-bloom-ink/20 bg-bloom-navy text-bloom-mustard">
    {src ? <Image src={src} alt="" fill unoptimized sizes="80px" className="object-cover" /> : <TypeIcon type={type} className="h-10 w-10" />}
  </div>
}

export default function ProductArtwork({ type, priority = false }: { type: string; priority?: boolean }) {
  const src = photo(type)
  return <div className="relative flex aspect-[4/3] min-w-0 flex-col items-center justify-center gap-3 overflow-hidden bg-bloom-navy text-bloom-cream">
    {src ? <Image src={src} alt={`Representative ${type} image; not the exact product`} fill unoptimized sizes="(max-width: 767px) 100vw, (max-width: 1279px) 45vw, 400px" className="object-cover" priority={priority} /> : <><TypeIcon type={type} className="h-24 w-24 text-bloom-mustard" /><span className="px-5 text-center text-sm">Product image unavailable</span></>}
    {src && <span className="absolute bottom-3 left-3 rounded-md bg-bloom-cream px-2 py-1 text-[11px] font-bold text-bloom-ink">Representative image</span>}
  </div>
}
