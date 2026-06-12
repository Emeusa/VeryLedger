'use client'

import { BrandLogo } from './BrandLogo'

export function MobileNav() {
  return (
    <header className="flex md:hidden h-14 items-center border-b border-slate-200 bg-white px-4">
      <BrandLogo imageClassName="w-32" />
    </header>
  )
}
