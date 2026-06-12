import type { Metadata } from 'next'
import './globals.css'
import { Providers } from './providers'
import { Toaster } from '@/components/ui/sonner'
import { cn } from '@/lib/utils'

export const metadata: Metadata = {
  title: {
    default: 'VeryLedger - Nigerian Bank Statement Analysis',
    template: '%s | VeryLedger',
  },
  description:
    'Upload your bank statement and get instant financial insights. Works with OPay, PalmPay, Access Bank, GTBank and more.',
  keywords: ['bank statement', 'Nigeria', 'financial analysis', 'OPay', 'PalmPay'],
  icons: {
    icon: [
      { url: '/favicon.ico?v=veryledger-2', sizes: 'any' },
      { url: '/favicon.png?v=veryledger-2', type: 'image/png' },
    ],
    shortcut: '/favicon.ico?v=veryledger-2',
    apple: '/favicon.png?v=veryledger-2',
  },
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
