import type { Metadata } from 'next'
import localFont from 'next/font/local'
import './fonts/fallbacks.css'
import './globals.css'
import AgeGateWrapper from './age-gate-wrapper'
import Navigation from '@/components/Navigation'
import Footer from '@/components/Footer'
import { Providers } from './providers'
import { BRAND_NAME, BRAND_DESCRIPTION } from '@/lib/brand'

const dmSans = localFont({
  src: './fonts/DMSans-latin.woff2',
  weight: '100 1000',
  style: 'normal',
  variable: '--font-dm-sans',
  display: 'swap',
  adjustFontFallback: false,
  fallback: ['DM Sans Fallback'],
})

const lobster = localFont({
  src: './fonts/Lobster-latin.woff2',
  weight: '400',
  style: 'normal',
  variable: '--font-lobster',
  display: 'swap',
  adjustFontFallback: false,
  fallback: ['Lobster Fallback'],
})

const fredoka = localFont({
  src: './fonts/Fredoka-latin.woff2',
  weight: '300 700',
  style: 'normal',
  variable: '--font-fredoka',
  display: 'swap',
  adjustFontFallback: false,
  fallback: ['Fredoka Fallback'],
})

const nunito = localFont({
  src: './fonts/Nunito-latin.woff2',
  weight: '400 800',
  style: 'normal',
  variable: '--font-nunito',
  display: 'swap',
  adjustFontFallback: false,
  fallback: ['Nunito Fallback'],
})

export const metadata: Metadata = {
  title: { default: BRAND_NAME, template: `%s | ${BRAND_NAME}` },
  description: BRAND_DESCRIPTION,
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className={`${fredoka.variable} ${nunito.variable} ${dmSans.variable} ${lobster.variable}`}>
      <body className="flex flex-col min-h-screen font-body bg-groovy-cream">
        <Providers>
          <AgeGateWrapper>
            <a className="bloom-skip" href="#main-content">Skip to content</a>
            <Navigation />
            <main id="main-content" tabIndex={-1} className="min-w-0 flex-1">
              {children}
            </main>
            <Footer />
          </AgeGateWrapper>
        </Providers>
      </body>
    </html>
  )
}
