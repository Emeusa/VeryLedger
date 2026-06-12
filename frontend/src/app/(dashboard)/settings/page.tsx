import Link from 'next/link'
import { Bell, CreditCard, ShieldCheck, UserCircle } from 'lucide-react'

import { buttonVariants } from '@/components/ui/button'
import { cn } from '@/lib/utils/classNames'

const settingsCards = [
  {
    title: 'Plan & usage limits',
    description: 'View your subscription, upload and page usage, trial status, cancellation options, and upgrade paths.',
    href: '/settings/subscription',
    cta: 'Upgrade plan',
    icon: CreditCard,
    active: true,
  },
  {
    title: 'Profile',
    description: 'Manage account identity, firm details, and reporting preferences when profile controls are enabled.',
    href: '/settings',
    cta: 'Coming soon',
    icon: UserCircle,
    active: false,
  },
  {
    title: 'Security',
    description: 'Review authentication, session, and access controls for your VeryLedger workspace.',
    href: '/settings',
    cta: 'Coming soon',
    icon: ShieldCheck,
    active: false,
  },
  {
    title: 'Notifications',
    description: 'Configure billing, processing, and review-queue alerts when notification controls are enabled.',
    href: '/settings',
    cta: 'Coming soon',
    icon: Bell,
    active: false,
  },
]

export default function SettingsPage() {
  return (
    <div className="mx-auto w-full max-w-[1440px] space-y-6">
      <div>
        <p className="text-sm font-medium text-slate-500">Settings</p>
        <h1 className="mt-2 text-2xl font-bold text-slate-950">Workspace settings</h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          Manage plan limits, account preferences, and workspace controls from one place.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {settingsCards.map(({ title, description, href, cta, icon: Icon, active }) => {
          const content = (
            <div
              className={cn(
                'flex h-full flex-col rounded-lg border bg-card p-5 transition-colors',
                active
                  ? 'border-brand-200 hover:border-brand-400 hover:bg-brand-50/40'
                  : 'border-slate-300/70 opacity-70'
              )}
            >
              <div className={cn(
                'flex h-11 w-11 items-center justify-center rounded-lg',
                active ? 'bg-brand-100 text-brand-700' : 'bg-slate-100 text-slate-500'
              )}>
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="mt-5 text-base font-semibold text-slate-950">{title}</h2>
              <p className="mt-2 flex-1 text-sm leading-6 text-slate-600">{description}</p>
              <span
                className={cn(
                  'mt-5',
                  active
                    ? buttonVariants({ variant: 'default', size: 'sm' })
                    : 'inline-flex h-8 items-center text-sm font-medium text-slate-500'
                )}
              >
                {cta}
              </span>
            </div>
          )

          return active ? (
            <Link key={title} href={href} className="block h-full">
              {content}
            </Link>
          ) : (
            <div key={title} className="h-full">
              {content}
            </div>
          )
        })}
      </div>
    </div>
  )
}
