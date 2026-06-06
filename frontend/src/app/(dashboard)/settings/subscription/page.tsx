'use client'

import Link from 'next/link'
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  Check,
  CreditCard,
  Loader2,
  RefreshCw,
  ShieldCheck,
  X,
} from 'lucide-react'
import { toast } from 'sonner'

import { Badge } from '@/components/ui/badge'
import { Button, buttonVariants } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  subscriptionsApi,
  type CurrentSubscription,
  type PlanDisplay,
  type PlanName,
} from '@/lib/api/subscriptions'
import { cn } from '@/lib/utils'

type PaidPlanName = Exclude<PlanName, 'free'>

const FEATURE_LABELS: Array<{
  key:
    | 'bulk_classification'
    | 'category_reports'
    | 'reference_transfer'
    | 'client_accounts'
    | 'branded_reports'
    | 'review_queue'
    | 'csv_export'
    | 'excel_export'
  label: string
}> = [
  { key: 'category_reports', label: 'Category deep-dive reports' },
  { key: 'bulk_classification', label: 'Bulk classification' },
  { key: 'reference_transfer', label: 'Statement-to-statement classification' },
  { key: 'client_accounts', label: 'Client accounts' },
  { key: 'review_queue', label: 'Review queue' },
  { key: 'branded_reports', label: 'Branded PDF reports' },
  { key: 'csv_export', label: 'CSV export' },
  { key: 'excel_export', label: 'Excel export' },
]

function formatDate(value?: string | null) {
  if (!value) return 'Not available'

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Not available'

  return new Intl.DateTimeFormat('en-NG', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(date)
}

function getDaysUntil(value?: string | null) {
  if (!value) return null

  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null

  const msPerDay = 24 * 60 * 60 * 1000
  return Math.max(0, Math.ceil((date.getTime() - Date.now()) / msPerDay))
}

function getErrorMessage(error: unknown, fallback: string) {
  if (
    typeof error === 'object' &&
    error !== null &&
    'response' in error &&
    typeof error.response === 'object' &&
    error.response !== null &&
    'data' in error.response
  ) {
    const data = error.response.data as {
      detail?: string | { message?: string; code?: string }
      message?: string
    }
    if (typeof data.detail === 'string') return data.detail
    if (data.detail?.message) return data.detail.message
    if (data.message) return data.message
  }

  return error instanceof Error ? error.message : fallback
}

function statusBadge(subscription: CurrentSubscription) {
  if (subscription.status === 'cancelled') {
    return <Badge variant="outline" className="border-slate-200 text-slate-600">Cancelled</Badge>
  }

  if (subscription.status === 'past_due') {
    return <Badge variant="destructive">Past Due</Badge>
  }

  if (subscription.is_on_trial || subscription.status === 'trialing') {
    return <Badge className="bg-brand-50 text-brand-700 hover:bg-brand-50">Trial</Badge>
  }

  return <Badge className="bg-emerald-50 text-emerald-700 hover:bg-emerald-50">Active</Badge>
}

function UsageMeter({
  label,
  used,
  limit,
  resetDate,
}: {
  label: string
  used: number
  limit: number
  resetDate?: string | null
}) {
  const pct = limit > 0 ? (used / limit) * 100 : 0
  const roundedPct = Math.round(pct)
  const colour = pct >= 80 ? 'red' : pct >= 60 ? 'amber' : 'green'
  const limitLabel = limit < 0 ? 'Unlimited' : limit.toLocaleString()

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex justify-between gap-3 text-sm">
        <span className="font-medium text-slate-700">{label}</span>
        <span className="text-slate-500">
          {used.toLocaleString()}/{limitLabel} used
        </span>
      </div>
      <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
        <div
          className={cn(
            'h-full rounded-full transition-all',
            colour === 'red'
              ? 'bg-red-500'
              : colour === 'amber'
                ? 'bg-amber-400'
                : 'bg-green-500'
          )}
          style={{ width: `${Math.min(pct, 100)}%` }}
        />
      </div>
      <div className="mt-2 flex items-center justify-between gap-3 text-xs text-slate-400">
        <span>
          {limit > 0
            ? `${roundedPct}% of limit`
            : 'No monthly cap on this resource'}
        </span>
        <span>Resets {formatDate(resetDate)}</span>
      </div>
    </div>
  )
}

function LoadingCard() {
  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <div className="h-4 w-28 rounded bg-slate-100" />
        <div className="h-8 w-72 rounded bg-slate-100" />
        <div className="h-4 w-96 max-w-full rounded bg-slate-100" />
      </div>
      <Card className="rounded-lg border-slate-200">
        <CardContent className="space-y-4 p-6">
          <div className="h-5 w-40 rounded bg-slate-100" />
          <div className="grid gap-4 md:grid-cols-2">
            <div className="h-24 rounded-lg bg-slate-100" />
            <div className="h-24 rounded-lg bg-slate-100" />
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

function UpgradeCard({
  plan,
  onStart,
  isStarting,
}: {
  plan: PlanDisplay
  onStart: (plan: PaidPlanName) => void
  isStarting: boolean
}) {
  return (
    <Card
      className={cn(
        'rounded-lg border-slate-200 bg-white',
        plan.plan === 'practice' && 'border-brand-300'
      )}
    >
      <CardHeader>
        <div className="flex items-center justify-between gap-3">
          <CardTitle className="text-lg text-slate-900">{plan.display_name}</CardTitle>
          {plan.trial_days > 0 && (
            <Badge variant="outline" className="border-brand-200 text-brand-700">
              {plan.trial_days}-day trial
            </Badge>
          )}
        </div>
        <CardDescription>{plan.tagline}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <p className="text-2xl font-semibold text-slate-950">{plan.price_display}</p>
          <p className="mt-1 text-xs text-slate-500">
            {plan.uploads_per_month} statements and {plan.pages_per_month} pages per month
          </p>
        </div>
        <Button
          className="w-full"
          onClick={() => onStart(plan.plan as PaidPlanName)}
          disabled={isStarting}
        >
          {isStarting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          Start {plan.trial_days || 14}-day trial
        </Button>
      </CardContent>
    </Card>
  )
}

export default function SubscriptionSettingsPage() {
  const [cancelOpen, setCancelOpen] = useState(false)
  const [isCancelling, setIsCancelling] = useState(false)
  const [initiatingPlan, setInitiatingPlan] = useState<PaidPlanName | null>(null)

  const {
    data: subscription,
    isLoading: subscriptionLoading,
    refetch: refetchSubscription,
  } = useQuery({
    queryKey: ['subscription-me'],
    queryFn: subscriptionsApi.getMe,
  })

  const { data: plans = [], isLoading: plansLoading } = useQuery({
    queryKey: ['subscription-plans'],
    queryFn: subscriptionsApi.getPlans,
  })

  const currentPlan = useMemo(() => {
    return plans.find((plan) => plan.plan === subscription?.plan)
  }, [plans, subscription?.plan])

  const upgradePlans = useMemo(() => {
    return plans.filter((plan) => plan.plan === 'business' || plan.plan === 'practice')
  }, [plans])

  const enabledFeatures = useMemo(() => {
    if (!currentPlan) return []

    return FEATURE_LABELS.map((feature) => ({
      ...feature,
      enabled: currentPlan.features[feature.key],
    }))
  }, [currentPlan])

  const startCheckout = async (plan: PaidPlanName) => {
    setInitiatingPlan(plan)
    try {
      const checkout = await subscriptionsApi.initiate(plan)
      window.location.assign(checkout.authorization_url)
    } catch (error) {
      toast.error(getErrorMessage(error, 'Could not start subscription checkout'))
    } finally {
      setInitiatingPlan(null)
    }
  }

  const cancelSubscription = async () => {
    setIsCancelling(true)
    try {
      const result = await subscriptionsApi.cancel('Cancelled from subscription settings')
      toast.success(result.message)
      setCancelOpen(false)
      await refetchSubscription()
    } catch (error) {
      toast.error(getErrorMessage(error, 'Could not cancel subscription'))
    } finally {
      setIsCancelling(false)
    }
  }

  if (subscriptionLoading || plansLoading) {
    return <LoadingCard />
  }

  if (!subscription) {
    return (
      <Card className="rounded-lg border-slate-200">
        <CardContent className="p-6">
          <p className="text-sm text-slate-600">
            Subscription details could not be loaded. Refresh the page and try again.
          </p>
        </CardContent>
      </Card>
    )
  }

  const usageResetDate = subscription.usage.period_resets_at
  const isCancelled = subscription.status === 'cancelled'
  const isFree = subscription.plan === 'free'
  const trialDaysLeft = getDaysUntil(subscription.trial_ends_at)

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-slate-500">Settings</p>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold text-slate-900">Subscription</h1>
          {statusBadge(subscription)}
        </div>
        <p className="mt-2 max-w-2xl text-sm text-slate-600">
          Manage your billing plan, monthly usage, and subscription access.
        </p>
      </div>

      {isFree && (
        <>
          <Card className="rounded-lg border-slate-200 bg-white">
            <CardHeader>
              <div className="flex items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-slate-900">Free plan</CardTitle>
                  <CardDescription>
                    Your account is currently using the Free plan.
                  </CardDescription>
                </div>
                <Badge variant="outline">Current plan</Badge>
              </div>
            </CardHeader>
            <CardContent>
              <div className="grid gap-4 md:grid-cols-2">
                <UsageMeter
                  label="Uploads"
                  used={subscription.usage.uploads_used}
                  limit={subscription.usage.uploads_limit}
                  resetDate={usageResetDate}
                />
                <UsageMeter
                  label="Pages"
                  used={subscription.usage.pages_used}
                  limit={subscription.usage.pages_limit}
                  resetDate={usageResetDate}
                />
              </div>
            </CardContent>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            {upgradePlans.map((plan) => (
              <UpgradeCard
                key={plan.plan}
                plan={plan}
                onStart={startCheckout}
                isStarting={initiatingPlan === plan.plan}
              />
            ))}
          </div>
        </>
      )}

      {!isFree && !isCancelled && (
        <>
          <Card className="rounded-lg border-slate-200 bg-white">
            <CardHeader>
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <CardTitle className="text-slate-900">
                      {subscription.plan_display}
                    </CardTitle>
                    {statusBadge(subscription)}
                  </div>
                  <CardDescription className="mt-1">
                    Your paid subscription is active for this billing period.
                  </CardDescription>
                </div>
                <CreditCard className="h-5 w-5 text-slate-400" />
              </div>
            </CardHeader>
            <CardContent className="space-y-5">
              {subscription.is_on_trial && trialDaysLeft !== null && (
                <div className="rounded-lg border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-800">
                  Trial ends in {trialDaysLeft} {trialDaysLeft === 1 ? 'day' : 'days'}.
                  Your first charge is scheduled for {formatDate(subscription.trial_ends_at)}.
                </div>
              )}

              {subscription.status === 'past_due' && (
                <div className="flex gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
                  <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
                  <p>
                    Your subscription is past due. Update your billing details to avoid losing paid access.
                  </p>
                </div>
              )}

              <div className="grid gap-4 md:grid-cols-2">
                <div className="rounded-lg border border-slate-200 p-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-slate-400">
                    Billing period
                  </p>
                  <p className="mt-2 text-sm font-medium text-slate-900">
                    Monthly subscription
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Next charge date: {formatDate(subscription.current_period_end)}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-200 p-4">
                  <p className="text-xs font-medium uppercase tracking-wide text-slate-400">
                    Access
                  </p>
                  <p className="mt-2 text-sm font-medium text-slate-900">
                    Renews automatically
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Current period ends {formatDate(subscription.current_period_end)}
                  </p>
                </div>
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <UsageMeter
                  label="Uploads"
                  used={subscription.usage.uploads_used}
                  limit={subscription.usage.uploads_limit}
                  resetDate={usageResetDate}
                />
                <UsageMeter
                  label="Pages"
                  used={subscription.usage.pages_used}
                  limit={subscription.usage.pages_limit}
                  resetDate={usageResetDate}
                />
              </div>
            </CardContent>
          </Card>

          <Card className="rounded-lg border-slate-200 bg-white">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-slate-900">
                <ShieldCheck className="h-5 w-5 text-emerald-600" />
                Features enabled
              </CardTitle>
              <CardDescription>
                Features available on your current plan.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid gap-3 md:grid-cols-2">
                {enabledFeatures.map((feature) => (
                  <div
                    key={feature.key}
                    className="flex items-center gap-3 text-sm text-slate-700"
                  >
                    <span
                      className={cn(
                        'flex h-5 w-5 flex-shrink-0 items-center justify-center rounded-full',
                        feature.enabled
                          ? 'bg-emerald-50 text-emerald-600'
                          : 'bg-slate-100 text-slate-400'
                      )}
                    >
                      {feature.enabled ? (
                        <Check className="h-3.5 w-3.5" />
                      ) : (
                        <X className="h-3.5 w-3.5" />
                      )}
                    </span>
                    {feature.label}
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          <Card className="rounded-lg border-red-100 bg-white">
            <CardHeader>
              <CardTitle className="text-slate-900">Cancel subscription</CardTitle>
              <CardDescription>
                Cancel billing while keeping access until the end of your current period.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Button variant="destructive" onClick={() => setCancelOpen(true)}>
                Cancel subscription
              </Button>
            </CardContent>
          </Card>
        </>
      )}

      {!isFree && isCancelled && (
        <Card className="rounded-lg border-slate-200 bg-white">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle className="text-slate-900">
                  Your subscription is cancelled
                </CardTitle>
                <CardDescription>
                  Paid access remains available until your current period ends.
                </CardDescription>
              </div>
              <Badge variant="outline" className="border-slate-200 text-slate-600">
                Cancelled
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-400">
                Access until
              </p>
              <p className="mt-2 text-sm font-medium text-slate-900">
                {formatDate(subscription.current_period_end)}
              </p>
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <UsageMeter
                label="Uploads"
                used={subscription.usage.uploads_used}
                limit={subscription.usage.uploads_limit}
                resetDate={usageResetDate}
              />
              <UsageMeter
                label="Pages"
                used={subscription.usage.pages_used}
                limit={subscription.usage.pages_limit}
                resetDate={usageResetDate}
              />
            </div>
            <Link
              href="/pricing"
              className={cn(buttonVariants({ variant: 'default' }), 'w-fit')}
            >
              <RefreshCw className="mr-2 h-4 w-4" />
              Reactivate
            </Link>
          </CardContent>
        </Card>
      )}

      <Dialog open={cancelOpen} onOpenChange={setCancelOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Cancel subscription?</DialogTitle>
            <DialogDescription>
              Your subscription will stop renewing. You will keep paid access until
              the end of the current billing period.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2 sm:justify-between">
            <Button
              variant="outline"
              onClick={() => setCancelOpen(false)}
              disabled={isCancelling}
            >
              Keep subscription
            </Button>
            <Button
              variant="destructive"
              onClick={cancelSubscription}
              disabled={isCancelling}
            >
              {isCancelling && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Confirm cancellation
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
