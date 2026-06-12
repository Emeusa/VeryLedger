'use client'

import { useMemo } from 'react'
import Link from 'next/link'
import Image from 'next/image'
import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight,
  BadgeCheck,
  Banknote,
  BarChart3,
  CheckCircle2,
  ChevronRight,
  DatabaseZap,
  Download,
  FileSpreadsheet,
  FileText,
  LockKeyhole,
  ReceiptText,
  ShieldCheck,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Upload,
  WalletCards,
} from 'lucide-react'
import { PublicNavbar } from '@/components/layout/PublicNavbar'
import { BrandLogo } from '@/components/layout/BrandLogo'
import { HeadlineCards } from '@/components/dashboard/HeadlineCards'
import { Button, buttonVariants } from '@/components/ui/button'
import { dashboardApi, type DashboardSummary } from '@/lib/api/dashboard'
import { subscriptionsApi, type PlanDisplay } from '@/lib/api/subscriptions'
import { useAuth } from '@/lib/hooks/useAuth'
import { cn } from '@/lib/utils/classNames'

const PLATFORMS = [
  {
    label: 'OPay',
    iconSrc: '/brand-icons/opay.svg',
    alt: 'OPay logo',
  },
  {
    label: 'PalmPay',
    iconSrc: '/brand-icons/palmpay.svg',
    alt: 'PalmPay logo',
  },
  {
    label: 'Access Bank',
    iconSrc: '/brand-icons/access-bank.png',
    alt: 'Access Bank logo',
  },
  {
    label: 'GTBank',
    iconSrc: '/brand-icons/gtbank.svg',
    alt: 'GTBank logo',
  },
  {
    label: 'Zenith Bank',
    iconSrc: '/brand-icons/zenith-bank.svg',
    alt: 'Zenith Bank logo',
  },
  {
    label: 'Kuda',
    iconSrc: '/brand-icons/kuda.svg',
    alt: 'Kuda logo',
  },
  {
    label: 'Moniepoint',
    iconSrc: '/brand-icons/moniepoint.svg',
    alt: 'Moniepoint logo',
  },
  {
    label: 'UBA',
    iconSrc: '/brand-icons/uba.png',
    alt: 'UBA logo',
  },
  {
    label: 'First Bank',
    iconSrc: '/brand-icons/first-bank.svg',
    alt: 'First Bank logo',
  },
  {
    label: 'Wema Bank',
    iconSrc: '/brand-icons/wema-bank.jpg',
    alt: 'Wema Bank logo',
  },
]

const STATUS_STEPS = [
  { label: 'Uploaded', icon: Upload, state: 'done' },
  { label: 'Parsing', icon: FileText, state: 'done' },
  { label: 'Classifying', icon: DatabaseZap, state: 'active' },
  { label: 'Report ready', icon: BadgeCheck, state: 'next' },
]

const SECURITY_CARDS = [
  {
    icon: ShieldCheck,
    title: 'Bank-level security',
    description: 'Every upload is authenticated, validated, and processed through protected backend services.',
  },
  {
    icon: FileSpreadsheet,
    title: 'Raw files deleted',
    description: 'Original statements are removed after processing so raw financial files do not linger.',
  },
  {
    icon: LockKeyhole,
    title: 'Private report links',
    description: 'Reports are delivered through short-lived download URLs instead of exposing storage keys.',
  },
]

const FEATURES = [
  {
    icon: Banknote,
    title: 'Works with every Nigerian bank',
    description: 'Upload PDF or Excel statements from OPay, PalmPay, Access Bank, GTBank, Zenith, UBA and more.',
  },
  {
    icon: BarChart3,
    title: 'Instant financial report',
    description: 'Get income, expenses, cash flow, top categories, reconciliation, and review items in one report.',
  },
  {
    icon: ShieldCheck,
    title: 'Privacy first',
    description: 'Your statement is processed securely and the raw statement file is deleted after analysis.',
  },
]

const WORKFLOW = [
  {
    step: '01',
    icon: Upload,
    title: 'Upload',
    description: 'Drop in a PDF or Excel statement from your banking app.',
  },
  {
    step: '02',
    icon: DatabaseZap,
    title: 'Analyze',
    description: 'We parse, classify, reconcile, and flag unclear transactions.',
  },
  {
    step: '03',
    icon: Download,
    title: 'Download',
    description: 'Export a clear PDF report or structured JSON data.',
  },
]

const REPORT_METRICS = [
  { label: 'Total income', value: '₦1.84M', tone: 'text-emerald-700', icon: TrendingUp },
  { label: 'Expenses', value: '₦1.21M', tone: 'text-red-700', icon: TrendingDown },
  { label: 'Net position', value: '₦630K', tone: 'text-emerald-700', icon: WalletCards },
]

const CATEGORY_ROWS = [
  { label: 'Sales and transfers in', amount: '₦920K', width: '92%' },
  { label: 'Supplier payments', amount: '₦540K', width: '54%' },
  { label: 'Cash withdrawals', amount: '₦180K', width: '18%' },
]

const PLAN_ORDER = ['free', 'business', 'practice']

const DEFAULT_DASHBOARD_SUMMARY: DashboardSummary = {
  latestNetPosition: 0,
  completedStatements: 0,
  pendingReview: 0,
  uploadedThisMonth: 0,
}

const PLAN_ICONS = {
  free: Sparkles,
  business: BadgeCheck,
  practice: Banknote,
} satisfies Record<string, typeof Sparkles>

function PlatformChip({
  platform,
}: {
  platform: (typeof PLATFORMS)[number]
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 shadow-sm',
        'transition-colors hover:border-slate-300 hover:bg-slate-50'
      )}
    >
      <span className="flex h-5 w-5 shrink-0 items-center justify-center overflow-hidden rounded-full bg-white ring-1 ring-slate-100">
        <Image
          src={platform.iconSrc}
          alt={platform.alt}
          width={16}
          height={16}
          className="h-4 w-4 object-contain"
        />
      </span>
      {platform.label}
    </span>
  )
}

function ProcessingStrip() {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
      <div className="grid gap-2 sm:grid-cols-4">
        {STATUS_STEPS.map(({ label, icon: Icon, state }) => (
          <div
            key={label}
            className={cn(
              'flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-semibold',
              state === 'done' && 'border-emerald-100 bg-emerald-50 text-emerald-700',
              state === 'active' && 'border-brand-100 bg-brand-50 text-brand-700',
              state === 'next' && 'border-slate-100 bg-slate-50 text-slate-500'
            )}
          >
            <span
              className={cn(
                'flex h-7 w-7 shrink-0 items-center justify-center rounded-md',
                state === 'done' && 'bg-emerald-100 text-emerald-700',
                state === 'active' && 'bg-brand-100 text-brand-700',
                state === 'next' && 'bg-white text-slate-500'
              )}
            >
              <Icon className="h-4 w-4" />
            </span>
            {label}
          </div>
        ))}
      </div>
    </div>
  )
}

interface ReportPreviewProps {
  isAuthenticated: boolean
  isLoading: boolean
  metrics: DashboardSummary | null
  hasError: boolean
}

function ReportPreview({
  isAuthenticated,
  isLoading,
  metrics,
  hasError,
}: ReportPreviewProps) {
  if (isAuthenticated) {
    if (isLoading) {
      return (
        <div className="w-full rounded-lg border border-slate-300/70 bg-card/95 p-4 shadow-sm sm:p-5 lg:p-6">
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="h-6 w-32 rounded bg-slate-100" />
              <div className="mt-3 h-4 w-72 max-w-full rounded bg-slate-100" />
            </div>
            <div className="h-10 w-36 rounded-lg bg-slate-100" />
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 md:grid-cols-4">
            {[0, 1, 2, 3].map((item) => (
              <div key={item} className="h-24 rounded-lg bg-slate-100" />
            ))}
          </div>
        </div>
      )
    }

    const previewMetrics = metrics ?? DEFAULT_DASHBOARD_SUMMARY

    return (
      <div className="w-full rounded-lg border border-slate-300/70 bg-card/95 p-3 shadow-sm sm:p-4">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-950">Dashboard</h2>
            <p className="mt-1 text-xs leading-5 text-slate-500 sm:text-sm">
              Track uploaded statements, processing status, and recent report results.
            </p>
            {hasError && (
              <p className="mt-2 text-xs font-medium text-amber-700">
                Live stats are temporarily unavailable. Open the dashboard for the latest details.
              </p>
            )}
          </div>
          <div className="flex gap-2">
            <Link
              href="/upload"
              className={cn(buttonVariants({ size: 'sm' }), 'bg-brand-600 text-white hover:bg-brand-700')}
            >
              <Upload className="mr-2 h-4 w-4" />
              Upload Statement
            </Link>
          </div>
        </div>
        <div className="mt-4">
          <HeadlineCards metrics={previewMetrics} compact />
        </div>
      </div>
    )
  }

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-md">
      <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Sample report</p>
          <h2 className="mt-1 text-base font-semibold text-slate-900">Cash flow summary</h2>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">
          <CheckCircle2 className="h-3.5 w-3.5" />
          Reconciled
        </span>
      </div>

      <div className="space-y-5 p-5">
        <div className="grid gap-3 sm:grid-cols-3">
          {REPORT_METRICS.map(({ icon: Icon, ...metric }) => (
            <div key={metric.label} className="rounded-lg border border-slate-100 bg-slate-50 p-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs text-slate-500">{metric.label}</p>
                  <p className={cn('mt-1 text-lg font-bold', metric.tone)}>{metric.value}</p>
                </div>
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white text-brand-600 ring-1 ring-slate-200">
                  <Icon className="h-4 w-4" />
                </span>
              </div>
            </div>
          ))}
        </div>

        <div>
          <div className="mb-3 flex items-center justify-between">
            <p className="text-sm font-semibold text-slate-900">Category breakdown</p>
            <p className="text-xs text-slate-400">March 2026</p>
          </div>
          <div className="space-y-3">
            {CATEGORY_ROWS.map((row) => (
              <div key={row.label}>
                <div className="mb-1 flex items-center justify-between gap-4 text-xs">
                  <span className="truncate text-slate-600">{row.label}</span>
                  <span className="font-semibold text-slate-900">{row.amount}</span>
                </div>
                <div className="h-2 rounded-full bg-slate-100">
                  <div className="h-2 rounded-full bg-brand-600" style={{ width: row.width }} />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="grid gap-3 border-t border-slate-100 pt-4 sm:grid-cols-2">
          <div className="rounded-lg bg-slate-50 p-3">
            <p className="text-xs text-slate-500">Needs review</p>
            <p className="mt-1 text-lg font-bold text-slate-900">7 transactions</p>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <p className="text-xs text-slate-500">Report time</p>
            <p className="mt-1 text-lg font-bold text-slate-900">Under 2 min</p>
          </div>
        </div>

        <div className="flex flex-col gap-2 sm:flex-row">
          <Button className="h-9 flex-1 bg-brand-600 text-white hover:bg-brand-700">
            <Download className="mr-2 h-4 w-4" />
            PDF report
          </Button>
          <Button variant="outline" className="h-9 flex-1">
            JSON data
          </Button>
        </div>
      </div>
    </div>
  )
}

export default function LandingPage() {
  const { user, isLoading: authLoading } = useAuth()
  const isAuthenticated = !!user
  const pricingHref = isAuthenticated ? '/settings/subscription' : '/login?redirect=/pricing'
  const heroCtaHref = authLoading ? '#' : isAuthenticated ? '/dashboard' : '/register'
  const heroCtaLabel = isAuthenticated ? 'Go to Dashboard' : 'Analyze My Statement'

  const {
    data: plans = [],
    isLoading: plansLoading,
    isError: plansError,
  } = useQuery({
    queryKey: ['subscription-plans'],
    queryFn: subscriptionsApi.getPlans,
  })

  const {
    data: dashboardSummary,
    isLoading: dashboardSummaryLoading,
    isError: dashboardSummaryError,
  } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: dashboardApi.getSummary,
    enabled: isAuthenticated && !authLoading,
  })

  const orderedPlans = useMemo(() => {
    return [...plans].sort(
      (a, b) => PLAN_ORDER.indexOf(a.plan) - PLAN_ORDER.indexOf(b.plan)
    )
  }, [plans])

  return (
    <div className="min-h-screen bg-white">
      <PublicNavbar />

      <section className={cn('bg-slate-50', isAuthenticated ? 'pt-16 md:pt-20' : 'pt-24')}>
        <div className={cn(
          'mx-auto px-4 sm:px-6 lg:px-8',
          isAuthenticated ? 'max-w-[1320px]' : 'max-w-[1120px]'
        )}>
          <div className={cn(
            'grid lg:items-center',
            isAuthenticated
              ? 'gap-8 pb-10 pt-3 lg:grid-cols-[minmax(420px,0.9fr)_minmax(700px,1.1fr)] lg:pb-12'
              : 'gap-10 pb-12 pt-10 lg:grid-cols-[0.95fr_1.05fr] lg:pb-16'
          )}>
            <div className={cn(isAuthenticated && 'order-2 max-w-[620px] lg:order-1 lg:max-w-none')}>
              <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-brand-100 bg-white px-3 py-1.5 text-xs font-semibold text-brand-700 shadow-sm">
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-50">
                  <Sparkles className="h-4 w-4" />
                </span>
                Statement analysis for Nigeria
              </div>

              <h1 className={cn(
                'font-bold leading-tight text-slate-950',
                isAuthenticated
                  ? 'max-w-[560px] text-4xl md:text-[44px] lg:text-[46px]'
                  : 'max-w-xl text-4xl md:text-5xl'
              )}>
                Turn bank statements into clean financial reports.
              </h1>

              <p className={cn(
                'mt-5 text-base leading-7 text-slate-600 md:text-lg',
                isAuthenticated ? 'max-w-[560px]' : 'max-w-xl'
              )}>
                Upload PDF or Excel statements from OPay, PalmPay, Access Bank, GTBank and more.
                Get income, expense, cash-flow, and reconciliation insights without manual spreadsheet work.
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                <Link
                  href={heroCtaHref}
                  className="inline-flex h-11 items-center justify-center rounded-lg bg-brand-600 px-5 text-sm font-medium text-white transition-colors hover:bg-brand-700"
                >
                  {authLoading ? 'Checking account...' : heroCtaLabel}
                  <ArrowRight className="ml-2 h-4 w-4" />
                </Link>
                <a
                  href="#how-it-works"
                  className="inline-flex h-11 items-center justify-center rounded-lg border border-slate-200 bg-white px-5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 hover:text-slate-950"
                >
                  <ReceiptText className="mr-2 h-4 w-4 text-brand-600" />
                  See how it works
                </a>
              </div>

              <div className="mt-8">
                <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Supported banks & platforms
                </p>
                <div className="flex flex-wrap gap-1.5 sm:gap-2">
                  {PLATFORMS.map((platform) => (
                    <PlatformChip key={platform.label} platform={platform} />
                  ))}
                </div>
              </div>
            </div>

            <div className={cn('space-y-3', isAuthenticated && 'order-1 lg:order-2')}>
              <div className={cn(isAuthenticated && 'mx-auto w-full max-w-[860px]')}>
                <ProcessingStrip />
              </div>
              <div className={cn(isAuthenticated && 'mx-auto w-full max-w-[860px]')}>
                <ReportPreview
                  isAuthenticated={isAuthenticated}
                  isLoading={dashboardSummaryLoading}
                  metrics={dashboardSummary ?? null}
                  hasError={dashboardSummaryError}
                />
              </div>
            </div>
          </div>

        </div>
      </section>

      <section className="border-y border-slate-100 bg-white py-10">
        <div className="section">
          <div className="grid gap-4 md:grid-cols-3">
            {SECURITY_CARDS.map(({ icon: Icon, title, description }) => (
              <div key={title} className="rounded-xl border border-slate-100 bg-white p-5 transition-colors hover:border-brand-100">
                <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-brand-50 ring-1 ring-brand-100">
                  <Icon className="h-6 w-6 text-brand-600" />
                </div>
                <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
                <p className="mt-2 text-sm leading-6 text-slate-500">{description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="features" className="bg-white py-16">
        <div className="section">
          <div className="mb-8 max-w-2xl">
            <p className="text-sm font-semibold uppercase tracking-wide text-brand-600">Features</p>
            <h2 className="mt-2 text-3xl font-bold text-slate-950">The useful report, not another spreadsheet.</h2>
          </div>
          <div className="grid gap-4 md:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, description }) => (
              <div key={title} className="rounded-xl border border-slate-200 bg-white p-6">
                <div className="mb-5 flex h-12 w-12 items-center justify-center rounded-xl bg-slate-50 ring-1 ring-slate-200">
                  <Icon className="h-6 w-6 text-brand-600" />
                </div>
                <h3 className="text-base font-semibold text-slate-900">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-500">{description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section id="how-it-works" className="bg-slate-50 py-16">
        <div className="section">
          <div className="grid gap-10 lg:grid-cols-[0.8fr_1.2fr] lg:items-start">
            <div>
              <p className="text-sm font-semibold uppercase tracking-wide text-brand-600">How it works</p>
              <h2 className="mt-2 text-3xl font-bold text-slate-950">From upload to report in minutes.</h2>
              <p className="mt-4 text-sm leading-6 text-slate-600">
                The workflow is built for repeated use: upload, review the result, then download the report when it is ready.
              </p>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              {WORKFLOW.map(({ icon: Icon, ...item }) => (
                <div key={item.step} className="rounded-xl border border-slate-200 bg-white p-5">
                  <div className="flex items-center justify-between gap-3">
                    <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-600 text-white">
                      <Icon className="h-5 w-5" />
                    </span>
                    <p className="text-xs font-bold text-brand-600">{item.step}</p>
                  </div>
                  <h3 className="mt-4 text-base font-semibold text-slate-900">{item.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-500">{item.description}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section id="pricing" className="bg-white py-16">
        <div className="section">
          <div className="mb-8 flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div>
              <p className="text-sm font-semibold uppercase tracking-wide text-brand-600">Pricing</p>
              <h2 className="mt-2 text-3xl font-bold text-slate-950">Start free, upgrade when ready.</h2>
            </div>
            <Link href={pricingHref} className="inline-flex items-center gap-1 text-sm font-semibold text-brand-600 hover:text-brand-700">
              View pricing <ChevronRight className="h-4 w-4" />
            </Link>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {plansLoading && [0, 1, 2].map((item) => (
              <div key={item} className="rounded-xl border border-slate-200 bg-white p-6">
                <div className="h-10 w-10 rounded-lg bg-slate-100" />
                <div className="mt-4 h-5 w-24 rounded bg-slate-100" />
                <div className="mt-4 h-8 w-32 rounded bg-slate-100" />
                <div className="mt-4 h-12 rounded bg-slate-100" />
                <div className="mt-6 h-10 rounded bg-slate-100" />
              </div>
            ))}

            {plansError && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-800 md:col-span-3">
                Pricing could not be loaded right now. Open the pricing page to try again.
              </div>
            )}

            {!plansLoading && !plansError && orderedPlans.map((plan: PlanDisplay) => {
              const Icon = PLAN_ICONS[plan.plan] ?? Sparkles
              const highlighted = plan.plan === 'practice'
              const uploadLimit = plan.uploads_per_month === -1
                ? 'Unlimited statements/month'
                : `${plan.uploads_per_month} statements/month`
              const pageLimit = plan.pages_per_month === -1
                ? 'Unlimited pages/month'
                : `${plan.pages_per_month} pages/month`

              return (
                <div
                  key={plan.plan}
                  className={cn(
                    'relative rounded-xl border p-6',
                    highlighted ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-200 bg-white'
                  )}
                >
                  {highlighted && (
                    <span className="absolute right-4 top-4 rounded-full bg-white/15 px-2.5 py-1 text-xs font-semibold text-white">
                      Most Popular
                    </span>
                  )}
                  <div className="flex items-center gap-3">
                    <span
                      className={cn(
                        'flex h-10 w-10 items-center justify-center rounded-lg',
                        highlighted ? 'bg-white/15 text-white' : 'bg-brand-50 text-brand-600'
                      )}
                    >
                      <Icon className="h-5 w-5" />
                    </span>
                    <h3 className={cn('text-base font-semibold', highlighted ? 'text-white' : 'text-slate-900')}>
                      {plan.display_name}
                    </h3>
                  </div>
                  <p className={cn('mt-4 text-3xl font-bold', highlighted ? 'text-white' : 'text-slate-950')}>
                    {plan.price_display}
                  </p>
                  {plan.trial_days > 0 && (
                    <span
                      className={cn(
                        'mt-3 inline-flex rounded-full px-2.5 py-1 text-xs font-semibold',
                        highlighted ? 'bg-white/15 text-white' : 'bg-brand-50 text-brand-700'
                      )}
                    >
                      {plan.trial_days}-day free trial
                    </span>
                  )}
                  <p className={cn('mt-3 text-sm leading-6', highlighted ? 'text-blue-50' : 'text-slate-500')}>
                    {plan.tagline}
                  </p>
                  <div className={cn('mt-4 space-y-2 text-sm', highlighted ? 'text-blue-50' : 'text-slate-600')}>
                    <p>{uploadLimit}</p>
                    <p>{pageLimit}</p>
                    {plan.max_active_clients > 0 && <p>{plan.max_active_clients} active clients included</p>}
                    {plan.features.excel_export && <p>Excel and CSV exports</p>}
                    {plan.features.review_queue && <p>Review queue and branded reports</p>}
                    {plan.extra_client_price_display && <p>{plan.extra_client_price_display}</p>}
                  </div>
                  <Link
                    href={pricingHref}
                    className={cn(
                      'mt-6 inline-flex h-10 w-full items-center justify-center rounded-lg text-sm font-medium transition-colors',
                      highlighted ? 'bg-white text-brand-700 hover:bg-blue-50' : 'bg-brand-600 text-white hover:bg-brand-700'
                    )}
                  >
                    {isAuthenticated ? 'Manage plan' : 'View pricing'}
                    <ArrowRight className="ml-2 h-4 w-4" />
                  </Link>
                </div>
              )
            })}
          </div>
        </div>
      </section>

      <section className="bg-slate-950 py-14">
        <div className="section">
          <div className="grid gap-8 border-b border-white/10 pb-10 md:grid-cols-[1.2fr_1fr] md:items-center">
            <div>
              <p className="text-sm font-semibold text-brand-500">Built for Nigerian financial workflows</p>
              <h2 className="mt-3 max-w-2xl text-3xl font-bold leading-tight text-white">
                Clear statement reports for individuals, founders, and small teams.
              </h2>
            </div>
            <div className="grid grid-cols-3 gap-3 text-center">
              <div>
                <p className="text-2xl font-bold text-white">10MB</p>
                <p className="mt-1 text-xs text-slate-500">Max upload</p>
              </div>
              <div>
                <p className="text-2xl font-bold text-white">PDF</p>
                <p className="mt-1 text-xs text-slate-500">Reports</p>
              </div>
              <div>
                <p className="text-2xl font-bold text-white">JSON</p>
                <p className="mt-1 text-xs text-slate-500">Exports</p>
              </div>
            </div>
          </div>

          <footer className="flex flex-col justify-between gap-6 pt-8 md:flex-row md:items-center">
            <div>
              <BrandLogo className="rounded-xl bg-white px-3 py-2" imageClassName="w-36" />
              <p className="mt-2 text-xs text-slate-500">Financial clarity from Nigerian bank statements.</p>
            </div>

            <div className="flex flex-wrap gap-5">
              <Link href="/privacy" className="text-xs text-slate-500 transition-colors hover:text-white">
                Privacy Policy
              </Link>
              <Link href="/terms" className="text-xs text-slate-500 transition-colors hover:text-white">
                Terms of Service
              </Link>
              <Link href="/contact" className="text-xs text-slate-500 transition-colors hover:text-white">
                Contact
              </Link>
              <span className="text-xs text-slate-600">Made for Nigeria</span>
            </div>
          </footer>
        </div>
      </section>
    </div>
  )
}
