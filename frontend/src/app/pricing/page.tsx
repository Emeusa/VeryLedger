'use client'

import Link from 'next/link'
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Check, Loader2, X } from 'lucide-react'
import { toast } from 'sonner'

import { Badge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import {
  subscriptionsApi,
  type PlanDisplay,
  type PlanName,
} from '@/lib/api/subscriptions'
import { useAuth } from '@/lib/hooks/useAuth'
import { cn } from '@/lib/utils'

const PLAN_ORDER: PlanName[] = ['free', 'business', 'practice']
const PLAN_RANK: Record<PlanName, number> = {
  free: 0,
  business: 1,
  practice: 2,
}

type FeatureRow = {
  label: string
  included: boolean
  highlight?: boolean
}

const formatLimit = (value: number, unit: string) => {
  if (value === -1) return `Unlimited ${unit}`
  return `${value.toLocaleString()} ${unit}`
}

const getPlanFeatures = (plan: PlanDisplay): FeatureRow[] => {
  const exportText =
    plan.features.excel_export && plan.features.csv_export
      ? 'PDF, Excel, CSV export'
      : 'Excel and CSV export'

  if (plan.plan === 'free') {
    return [
      {
        label: `${plan.uploads_per_month} statements/month`,
        included: plan.uploads_per_month > 0,
      },
      {
        label: `${plan.pages_per_month} pages/month`,
        included: plan.pages_per_month > 0,
      },
      { label: 'Cash flow report', included: true },
      { label: 'PDF export', included: true },
      {
        label: 'Category deep-dive reports',
        included: plan.features.category_reports,
      },
      {
        label: 'Bulk classification',
        included: plan.features.bulk_classification,
      },
      {
        label: 'Excel and CSV export',
        included: plan.features.excel_export || plan.features.csv_export,
      },
      { label: 'Client accounts', included: plan.features.client_accounts },
    ]
  }

  if (plan.plan === 'business') {
    return [
      {
        label: `${plan.uploads_per_month} statements/month`,
        included: plan.uploads_per_month > 0,
      },
      {
        label: `${plan.pages_per_month} pages/month`,
        included: plan.pages_per_month > 0,
      },
      {
        label: 'Cash flow + category reports',
        included: plan.features.category_reports,
      },
      {
        label: 'Bulk classification',
        included: plan.features.bulk_classification,
      },
      { label: exportText, included: plan.features.excel_export || plan.features.csv_export },
      {
        label: 'Email + WhatsApp support',
        included: plan.support_tier !== 'none',
      },
      {
        label: 'Multiple client accounts',
        included: plan.features.client_accounts,
      },
      {
        label: 'Statement-to-statement classification',
        included: plan.features.reference_transfer,
      },
      {
        label: 'Branded reports',
        included: plan.features.branded_reports,
      },
    ]
  }

  return [
    {
      label: `${plan.uploads_per_month} statements/month`,
      included: plan.uploads_per_month > 0,
    },
    {
      label: `${plan.pages_per_month} pages/month`,
      included: plan.pages_per_month > 0,
    },
    {
      label: 'All reports + category deep-dives',
      included: plan.features.category_reports,
    },
    {
      label: 'Bulk classification',
      included: plan.features.bulk_classification,
    },
    {
      label: 'Statement-to-statement classification',
      included: plan.features.reference_transfer,
      highlight: true,
    },
    {
      label: `${plan.max_active_clients} active clients (expandable)`,
      included: plan.max_active_clients > 0,
    },
    { label: 'Multi-client workspace', included: plan.features.client_accounts },
    {
      label: 'Review queue across all clients',
      included: plan.features.review_queue,
    },
    {
      label: 'Accountant-branded PDF reports',
      included: plan.features.branded_reports,
    },
    { label: exportText, included: plan.features.excel_export || plan.features.csv_export },
    { label: 'Priority support', included: plan.support_tier === 'priority' },
  ]
}

const comparisonRows = [
  {
    label: 'Monthly statements',
    value: (plan: PlanDisplay) => formatLimit(plan.uploads_per_month, 'statements'),
  },
  {
    label: 'Monthly pages',
    value: (plan: PlanDisplay) => formatLimit(plan.pages_per_month, 'pages'),
  },
  { label: 'Cash flow reports', value: () => true },
  {
    label: 'Category deep-dives',
    value: (plan: PlanDisplay) => plan.features.category_reports,
  },
  {
    label: 'Bulk classification',
    value: (plan: PlanDisplay) => plan.features.bulk_classification,
  },
  {
    label: 'Statement-to-statement classification',
    value: (plan: PlanDisplay) => plan.features.reference_transfer,
  },
  {
    label: 'Client accounts',
    value: (plan: PlanDisplay) => plan.features.client_accounts,
  },
  {
    label: 'Active clients',
    value: (plan: PlanDisplay) =>
      plan.max_active_clients === 0
        ? false
        : formatLimit(plan.max_active_clients, 'clients'),
  },
  {
    label: 'Review queue',
    value: (plan: PlanDisplay) => plan.features.review_queue,
  },
  {
    label: 'Branded PDF reports',
    value: (plan: PlanDisplay) => plan.features.branded_reports,
  },
  { label: 'PDF export', value: () => true },
  {
    label: 'Excel export',
    value: (plan: PlanDisplay) => plan.features.excel_export,
  },
  {
    label: 'CSV export',
    value: (plan: PlanDisplay) => plan.features.csv_export,
  },
  {
    label: 'Support',
    value: (plan: PlanDisplay) => {
      if (plan.support_tier === 'priority') return 'Priority'
      if (plan.support_tier === 'basic') return 'Email + WhatsApp'
      return false
    },
  },
  {
    label: 'Trial',
    value: (plan: PlanDisplay) =>
      plan.trial_days > 0 ? `${plan.trial_days}-day free trial` : false,
  },
  {
    label: 'Extra clients addon',
    value: (plan: PlanDisplay) => plan.extra_client_price_display || false,
  },
]

const faqItems = [
  {
    question: 'What counts as a page?',
    answer:
      'For PDFs, each PDF page counts as one page. For Excel uploads, every 500 rows counts as one page, with a minimum of one page per upload.',
  },
  {
    question: 'What happens when I reach my limits?',
    answer:
      'Uploads pause until your monthly cycle resets or you upgrade. Existing reports remain available, and you can still review work already completed.',
  },
  {
    question: 'Can I cancel anytime?',
    answer:
      'Yes. You can cancel from your account settings, and paid access continues until the end of the current billing period.',
  },
  {
    question: 'What is the 14-day trial?',
    answer:
      'Business and Practice include a 14-day trial for eligible accounts, so you can test the workflow before regular billing begins.',
  },
  {
    question: 'Can I add more clients to the Practice plan?',
    answer:
      'Yes. Practice includes a base client allowance, and extra client slots can be added monthly when your firm grows.',
  },
  {
    question: 'What happens to my data if I cancel?',
    answer:
      'Your reports stay in your account. Paid-only features stop after the active billing period ends, but your stored report history remains available under the product retention rules.',
  },
]

function PlanFeatureItem({ feature }: { feature: FeatureRow }) {
  return (
    <li className='flex items-start gap-3 text-sm text-slate-600'>
      <span
        className={cn(
          'mt-0.5 flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full',
          feature.included
            ? 'bg-emerald-50 text-emerald-600'
            : 'bg-slate-100 text-slate-400'
        )}
      >
        {feature.included ? <Check className='h-3.5 w-3.5' /> : <X className='h-3.5 w-3.5' />}
      </span>
      <span className={cn(feature.highlight && 'font-medium text-brand-700')}>
        {feature.label}
        {feature.highlight && <span className='ml-1 text-xs text-brand-600'>exclusive</span>}
      </span>
    </li>
  )
}

function ComparisonValue({ value }: { value: string | boolean }) {
  if (typeof value === 'string') {
    return <span className='text-sm text-slate-700'>{value}</span>
  }

  return value ? (
    <Check className='mx-auto h-4 w-4 text-emerald-600' />
  ) : (
    <X className='mx-auto h-4 w-4 text-slate-300' />
  )
}

export default function PricingPage() {
  const { user, isLoading: authLoading } = useAuth()
  const [initiatingPlan, setInitiatingPlan] = useState<PlanName | null>(null)

  const {
    data: plans = [],
    isLoading: plansLoading,
    isError: plansError,
  } = useQuery({
    queryKey: ['subscription-plans'],
    queryFn: subscriptionsApi.getPlans,
  })

  const { data: subscription, isLoading: subscriptionLoading } = useQuery({
    queryKey: ['subscription-me'],
    queryFn: subscriptionsApi.getMe,
    enabled: !!user,
  })

  const orderedPlans = useMemo(() => {
    return [...plans].sort(
      (a, b) => PLAN_ORDER.indexOf(a.plan) - PLAN_ORDER.indexOf(b.plan)
    )
  }, [plans])

  const currentPlan = subscription?.plan ?? 'free'
  const currentRank = PLAN_RANK[currentPlan]

  const handleInitiate = async (plan: PlanName) => {
    if (plan === 'free') return

    setInitiatingPlan(plan)
    try {
      const checkout = await subscriptionsApi.initiate(plan)
      window.location.assign(checkout.authorization_url)
    } catch (error) {
      toast.error(
        error instanceof Error
          ? error.message
          : 'Could not start subscription checkout'
      )
    } finally {
      setInitiatingPlan(null)
    }
  }

  const renderCta = (plan: PlanDisplay) => {
    if (!user && !authLoading) {
      return (
        <Link
          href={`/register?plan=${plan.plan}`}
          className={cn(
            buttonVariants({
              variant: plan.plan === 'practice' ? 'default' : 'outline',
            }),
            'w-full'
          )}
        >
          Get Started
          <ArrowRight className='ml-2 h-4 w-4' />
        </Link>
      )
    }

    if (authLoading || subscriptionLoading) {
      return (
        <Button className='w-full' disabled>
          <Loader2 className='mr-2 h-4 w-4 animate-spin' />
          Checking plan
        </Button>
      )
    }

    if (plan.plan === currentPlan) {
      return (
        <Button className='w-full' disabled>
          Current Plan
        </Button>
      )
    }

    if (PLAN_RANK[plan.plan] < currentRank) {
      return (
        <Link
          href='/settings'
          className={cn(buttonVariants({ variant: 'secondary' }), 'w-full')}
        >
          Downgrade
        </Link>
      )
    }

    if (plan.plan === 'free') {
      return (
        <Link
          href='/settings'
          className={cn(buttonVariants({ variant: 'secondary' }), 'w-full')}
        >
          Downgrade
        </Link>
      )
    }

    return (
      <Button
        className='w-full'
        onClick={() => handleInitiate(plan.plan)}
        disabled={initiatingPlan === plan.plan}
      >
        {initiatingPlan === plan.plan && (
          <Loader2 className='mr-2 h-4 w-4 animate-spin' />
        )}
        Upgrade to {plan.display_name}
      </Button>
    )
  }

  const practiceExtraClientCopy =
    orderedPlans.find((plan) => plan.plan === 'practice')?.extra_client_price_display

  return (
    <main className='min-h-screen bg-slate-50'>
      <section className='border-b border-slate-200 bg-white'>
        <div className='mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8'>
          <div className='mb-10 flex items-center justify-between gap-4'>
            <Link href='/' className='text-sm font-semibold text-slate-900'>
              BStatAnalysis
            </Link>
            <Link
              href={user ? '/dashboard' : '/login'}
              className='text-sm font-medium text-slate-500 transition-colors hover:text-slate-900'
            >
              {user ? 'Dashboard' : 'Log in'}
            </Link>
          </div>
          <div className='max-w-3xl'>
            <h1 className='text-4xl font-bold tracking-tight text-slate-950 sm:text-5xl'>
              Simple, transparent pricing
            </h1>
            <p className='mt-4 text-base text-slate-600 sm:text-lg'>
              All prices include VAT. Cancel anytime.
            </p>
          </div>
        </div>
      </section>

      <section className='mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8'>
        {plansLoading && (
          <div className='grid gap-5 lg:grid-cols-3'>
            {[0, 1, 2].map((item) => (
              <Card key={item} className='rounded-lg border-slate-200'>
                <CardHeader>
                  <div className='h-5 w-24 rounded bg-slate-100' />
                  <div className='h-4 w-40 rounded bg-slate-100' />
                </CardHeader>
                <CardContent>
                  <div className='h-10 w-36 rounded bg-slate-100' />
                  <div className='mt-6 h-10 rounded bg-slate-100' />
                  <div className='mt-6 space-y-3'>
                    {[0, 1, 2, 3, 4].map((row) => (
                      <div key={row} className='h-4 rounded bg-slate-100' />
                    ))}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}

        {plansError && (
          <Card className='rounded-lg border-slate-200 bg-white'>
            <CardContent className='py-8 text-sm text-slate-600'>
              Could not load pricing plans. Please try again in a moment.
            </CardContent>
          </Card>
        )}

        {!plansLoading && !plansError && (
          <>
            <div className='grid gap-5 lg:grid-cols-3'>
              {orderedPlans.map((plan) => {
                const isPractice = plan.plan === 'practice'
                const features = getPlanFeatures(plan)

                return (
                  <Card
                    key={plan.plan}
                    className={cn(
                      'relative rounded-lg border-slate-200 bg-white shadow-sm',
                      isPractice && 'border-brand-500 shadow-md'
                    )}
                  >
                    {isPractice && (
                      <div className='absolute right-4 top-4'>
                        <Badge className='bg-brand-600 text-white hover:bg-brand-600'>
                          Most Popular
                        </Badge>
                      </div>
                    )}
                    <CardHeader className='space-y-3 pb-5'>
                      <div>
                        <CardTitle className='text-xl text-slate-950'>
                          {plan.display_name}
                        </CardTitle>
                        <p className='mt-2 text-sm text-slate-500'>{plan.tagline}</p>
                      </div>
                      <div>
                        <div className='text-3xl font-bold text-slate-950'>
                          {plan.price_display}
                        </div>
                        {plan.trial_days > 0 && (
                          <Badge variant='outline' className='mt-3 border-brand-200 text-brand-700'>
                            {plan.trial_days}-day free trial
                          </Badge>
                        )}
                      </div>
                    </CardHeader>
                    <CardContent>
                      {renderCta(plan)}
                      <div className='my-6 h-px bg-slate-100' />
                      <ul className='space-y-3'>
                        {features.map((feature) => (
                          <PlanFeatureItem key={feature.label} feature={feature} />
                        ))}
                      </ul>
                      {plan.plan === 'practice' && plan.extra_client_price_display && (
                        <p className='mt-5 rounded-md bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700'>
                          {plan.extra_client_price_display}
                        </p>
                      )}
                    </CardContent>
                  </Card>
                )
              })}
            </div>

            <section className='mt-12'>
              <div className='mb-5'>
                <h2 className='text-2xl font-semibold text-slate-950'>FAQ</h2>
                <p className='mt-1 text-sm text-slate-500'>
                  Clear answers for billing, limits, and data access.
                </p>
              </div>
              <div className='grid gap-4 md:grid-cols-2'>
                {faqItems.map((item) => (
                  <Card key={item.question} className='rounded-lg border-slate-200 bg-white'>
                    <CardContent className='p-5'>
                      <h3 className='text-sm font-semibold text-slate-900'>
                        {item.question}
                      </h3>
                      <p className='mt-2 text-sm leading-6 text-slate-600'>
                        {item.question === 'Can I add more clients to the Practice plan?' &&
                        practiceExtraClientCopy
                          ? `Yes. Practice includes a base client allowance, and extra client slots are available at ${practiceExtraClientCopy}.`
                          : item.answer}
                      </p>
                    </CardContent>
                  </Card>
                ))}
              </div>
            </section>

            <section className='mt-12'>
              <div className='mb-5'>
                <h2 className='text-2xl font-semibold text-slate-950'>
                  Feature comparison
                </h2>
                <p className='mt-1 text-sm text-slate-500'>
                  Side-by-side limits and feature access across all plans.
                </p>
              </div>
              <Card className='overflow-hidden rounded-lg border-slate-200 bg-white'>
                <div className='overflow-x-auto'>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead className='min-w-56'>Feature</TableHead>
                        {orderedPlans.map((plan) => (
                          <TableHead key={plan.plan} className='min-w-36 text-center'>
                            {plan.display_name}
                          </TableHead>
                        ))}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {comparisonRows.map((row) => (
                        <TableRow key={row.label}>
                          <TableCell className='font-medium text-slate-700'>
                            {row.label}
                          </TableCell>
                          {orderedPlans.map((plan) => (
                            <TableCell key={plan.plan} className='text-center'>
                              <ComparisonValue value={row.value(plan)} />
                            </TableCell>
                          ))}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </Card>
            </section>
          </>
        )}
      </section>
    </main>
  )
}
