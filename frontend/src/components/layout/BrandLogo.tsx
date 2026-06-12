import Image from 'next/image'
import Link from 'next/link'
import { cn } from '@/lib/utils/classNames'

interface BrandLogoProps {
  className?: string
  imageClassName?: string
  priority?: boolean
}

export function BrandLogo({ className, imageClassName, priority = false }: BrandLogoProps) {
  return (
    <Link
      href="/"
      className={cn('inline-flex items-center', className)}
      aria-label="VeryLedger home"
    >
      <Image
        src="/veryledger-logo.png"
        alt="VeryLedger"
        width={220}
        height={70}
        priority={priority}
        className={cn('h-auto w-36', imageClassName)}
      />
    </Link>
  )
}
