'use client'

import React from 'react'
import Image from 'next/image'
import { BRAND_NAME } from '@/lib/brand'

interface AgeGateProps {
  onVerify: () => void
}

export default function AgeGate({ onVerify }: AgeGateProps) {
  const handleConfirm = () => {
    localStorage.setItem('age_verified', 'true')
    onVerify()
  }

  return (
    <div role="dialog" aria-modal="true" aria-labelledby="age-gate-title" className="bloom-shell bloom-dark fixed inset-0 z-50 overflow-y-auto bg-bloom-navy font-bloom">
      <Image src="/images/mountain-bloom/groovy-van-hero.jpg" alt="" fill priority unoptimized sizes="100vw" className="object-cover object-[center_40%]" />
      <div aria-hidden="true" className="fixed inset-0 bg-bloom-navy/60" />
      <div className="relative flex min-h-full items-center justify-center p-5">
        <div className="w-full max-w-md rounded-[2rem] bg-bloom-navy p-7 text-bloom-cream shadow-[6px_6px_0_#102A32] sm:p-9">
          <p className="font-bloom-display text-2xl text-bloom-mustard">{BRAND_NAME}</p>
          <h2 id="age-gate-title" className="bloom-title mt-4 text-5xl">Welcome!</h2>
          <p className="mt-4 leading-relaxed">
            This site is only for individuals 21 years of age or older. Please confirm your age to continue.
          </p>

          <div className="mt-7 grid gap-3">
            <button onClick={handleConfirm} className="bloom-button w-full">
              I am 21 or older — Enter
            </button>
            <button
              onClick={() => window.location.href = 'https://www.google.com'}
              className="min-h-[44px] w-full rounded-full border border-bloom-cream/50 px-5 text-sm font-bold underline-offset-4 hover:underline"
            >
              I am under 21 — Exit
            </button>
          </div>

          <p className="mt-7 border-t border-bloom-cream/20 pt-5 text-xs leading-relaxed text-bloom-cream/85">
            This site is for informational purposes only. It does not sell, distribute, or promote controlled substances. Not affiliated with any dispensary or retailer.
          </p>
        </div>
      </div>
    </div>
  )
}
