'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import type { LucideIcon } from 'lucide-react'
import {
  LayoutDashboard, Upload,
  Settings, CreditCard, LogOut, BarChart3, Users, ListChecks, Gauge
} from 'lucide-react'
import { cn } from '@/lib/utils/classNames'
import { useAuth } from '@/lib/hooks/useAuth'
import { Avatar, AvatarFallback } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Features, useFeature } from '@/lib/context/FeatureFlagContext'
import { reviewQueueApi } from '@/lib/api/statements'
import { subscriptionsApi } from '@/lib/api/subscriptions'
import { BrandLogo } from './BrandLogo'

interface NavItem {
  href: string
  label: string
  icon: LucideIcon
  badge?: number
}

const navItems: NavItem[] = [
  { href: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { href: '/upload', label: 'Upload Statement', icon: Upload },
  { href: '/reports', label: 'Reports', icon: BarChart3 },
  { href: '/pricing', label: 'Pricing', icon: CreditCard },
  { href: '/settings/subscription', label: 'Plan & Limits', icon: Gauge },
  { href: '/settings', label: 'Settings', icon: Settings },
]

export function Sidebar() {
  const pathname = usePathname()
  const { user, signOut } = useAuth()
  const clientAccountsEnabled = useFeature(Features.CLIENT_ACCOUNTS)
  const { data: subscription } = useQuery({
    queryKey: ['subscription-me'],
    queryFn: subscriptionsApi.getMe,
    staleTime: 5 * 60 * 1000,
    enabled: !!user,
  })
  const { data: queueData } = useQuery({
    queryKey: ['queue-count'],
    queryFn: reviewQueueApi.getCount,
    refetchInterval: 60_000,
    enabled: !!user && clientAccountsEnabled,
  })

  const initials = user?.email?.slice(0, 2).toUpperCase() || 'VL'
  const queueCount = queueData?.count ?? 0
  const uploadPct = subscription?.usage.upload_pct ?? 0
  const showUploadUsage = uploadPct >= 60
  const uploadLimitReached = uploadPct >= 100
  const planLabel = subscription?.plan
    ? `${subscription.plan.charAt(0).toUpperCase()}${subscription.plan.slice(1)} plan`
    : 'Plan loading'
  const uploadLimitLabel =
    subscription && subscription.usage.uploads_limit > 0
      ? subscription.usage.uploads_limit.toLocaleString()
      : 'Unlimited'
  const visibleNavItems = clientAccountsEnabled
    ? [
        navItems[0],
        { href: '/clients', label: 'Clients', icon: Users },
        {
          href: '/review-queue',
          label: 'Review Queue',
          icon: ListChecks,
          badge: queueCount > 0 ? queueCount : undefined,
        },
        ...navItems.slice(1),
      ]
    : navItems

  return (
    <div className="flex flex-col h-full bg-white border-r border-slate-100">
      {/* Logo */}
      <div className="flex items-center px-6 py-5 border-b border-slate-100">
        <BrandLogo imageClassName="w-40" />
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-4 py-6 space-y-1">
        {visibleNavItems.map(({ href, label, icon: Icon, badge }) => {
          const isActive = href === '/settings'
            ? pathname === href
            : pathname === href || pathname.startsWith(href + '/')
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                'flex items-center gap-3 py-2.5 rounded-lg text-sm font-medium transition-colors',
                isActive
                  ? 'bg-slate-50 text-slate-900 border-l-2 border-brand-600 pl-[10px]'
                  : 'text-slate-500 hover:text-slate-900 hover:bg-slate-50 pl-3 border-l-2 border-transparent'
              )}
            >
              <Icon className={cn('w-5 h-5', isActive ? 'text-brand-600' : 'text-slate-400')} />
              <span className="flex-1">{label}</span>
              {badge && badge > 0 && (
                <span className="min-w-5 rounded-full bg-red-500 px-1.5 py-0.5 text-center text-xs font-bold text-white">
                  {badge > 99 ? '99+' : badge}
                </span>
              )}
            </Link>
          )
        })}
      </nav>

      {subscription && showUploadUsage && (
        <Link href="/settings/subscription" className="block px-4 pb-3">
          <div
            className={cn(
              'rounded-xl border p-3 text-xs transition-colors',
              uploadLimitReached
                ? 'border-red-200 bg-red-50 hover:bg-red-100/70'
                : 'border-amber-200 bg-amber-50 hover:bg-amber-100/70'
            )}
          >
            <div className="mb-1 flex items-center justify-between gap-2">
              <span className="font-medium text-slate-700">Uploads</span>
              <span
                className={cn(
                  uploadLimitReached
                    ? 'font-semibold text-red-600'
                    : 'text-slate-500'
                )}
              >
                {subscription.usage.uploads_used.toLocaleString()}/{uploadLimitLabel}
              </span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-white">
              <div
                className={cn(
                  'h-full rounded-full transition-all',
                  uploadLimitReached ? 'bg-red-500' : 'bg-amber-400'
                )}
                style={{ width: `${Math.min(uploadPct, 100)}%` }}
              />
            </div>
            {uploadLimitReached && (
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Badge variant="destructive">Limit reached</Badge>
                <p className="font-medium text-red-600">Upgrade to upload more</p>
              </div>
            )}
          </div>
        </Link>
      )}

      {/* User section */}
      <div className="px-4 py-4 border-t border-slate-100">
        <div className="flex items-center gap-3 px-3 py-2 mb-2">
          <Avatar className="w-8 h-8">
            <AvatarFallback className="bg-brand-100 text-brand-700 text-xs font-bold">
              {initials}
            </AvatarFallback>
          </Avatar>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-slate-900 truncate">
              {user?.email}
            </p>
            <p className="text-xs text-slate-500">{planLabel}</p>
          </div>
        </div>
        <Button
          variant="ghost"
          size="sm"
          className="w-full justify-start text-slate-500 hover:text-red-600"
          onClick={signOut}
        >
          <LogOut className="w-4 h-4 mr-2" />
          Sign out
        </Button>
      </div>
    </div>
  )
}
