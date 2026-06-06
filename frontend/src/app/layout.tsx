import type { Metadata } from 'next'
import './globals.css'
import { Providers } from './providers'
import { Toaster } from '@/components/ui/sonner'
import { cn } from '@/lib/utils'

export const metadata: Metadata = {
  title: {
    default: 'BStatAnalysis - Nigerian Bank Statement Analysis',
    template: '%s | BStatAnalysis',
  },
  description:
    'Upload your bank statement and get instant financial insights. Works with OPay, PalmPay, Access Bank, GTBank and more.',
  keywords: ['bank statement', 'Nigeria', 'financial analysis', 'OPay', 'PalmPay'],
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html lang="en" className={cn('h-full antialiased', 'font-sans')} suppressHydrationWarning>
      <body className="min-h-full flex flex-col">
        <Providers>
          {children}
          <Toaster />
        </Providers>
      </body>
    </html>
  )
}
