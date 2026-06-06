'use client'

import { useQuery } from '@tanstack/react-query'
import Link from 'next/link'
import { AlertTriangle, ArrowRight, FolderOpen, Loader2 } from 'lucide-react'
import { useSearchParams } from 'next/navigation'
import { Suspense, useState } from 'react'
import { DropZone } from '@/components/upload/DropZone'
import { buttonVariants } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { clientAccountsApi } from '@/lib/api/statements'
import { subscriptionsApi } from '@/lib/api/subscriptions'
import { Features, useFeature } from '@/lib/context/FeatureFlagContext'
import { cn } from '@/lib/utils'

const UNASSIGNED_CLIENT = 'unassigned'

function UploadPageContent() {
  const searchParams = useSearchParams()
  const isClientAccountsEnabled = useFeature(Features.CLIENT_ACCOUNTS)
  const preselectedClientId = searchParams.get('client')
  const [selectedClientAccount, setSelectedClientAccount] = useState<string | null>(
    preselectedClientId
  )

  const { data: accountsData } = useQuery({
    queryKey: ['client-accounts-for-upload'],
    queryFn: () => clientAccountsApi.list(),
    enabled: isClientAccountsEnabled,
  })

  const { data: subscription, isLoading: subscriptionLoading } = useQuery({
    queryKey: ['subscription-me'],
    queryFn: subscriptionsApi.getMe,
    staleTime: 5 * 60 * 1000,
  })

  const uploadsLimit = subscription?.usage.uploads_limit ?? 0
  const uploadsUsed = subscription?.usage.uploads_used ?? 0
  const pagesLimit = subscription?.usage.pages_limit ?? 0
  const pagesUsed = subscription?.usage.pages_used ?? 0
  const uploadsLimitReached = uploadsLimit > 0 && uploadsUsed >= uploadsLimit
  const pagesRemaining = pagesLimit > 0 ? Math.max(pagesLimit - pagesUsed, 0) : null
  const showPageWarning = pagesRemaining !== null && pagesRemaining < 10

  return (
    <div className="mx-auto max-w-4xl space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Upload statement</h1>
        <p className="mt-2 text-sm text-slate-500">
          Upload a Nigerian bank or wallet statement to generate cash-flow insights,
          transaction classifications, and downloadable reports.
        </p>
      </div>

      <div className="grid gap-4 rounded-xl border border-slate-200 bg-white p-4 md:grid-cols-3">
        <div>
          <p className="text-sm font-semibold text-slate-900">File types</p>
          <p className="mt-1 text-sm text-slate-500">PDF and Excel .xlsx files only</p>
        </div>
        <div>
          <p className="text-sm font-semibold text-slate-900">Maximum size</p>
          <p className="mt-1 text-sm text-slate-500">10MB per statement</p>
        </div>
        <div>
          <p className="text-sm font-semibold text-slate-900">Processing</p>
          <p className="mt-1 text-sm text-slate-500">Runs securely in the background</p>
        </div>
      </div>

      {isClientAccountsEnabled && (
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <Label className="flex items-center gap-2 text-sm font-medium text-slate-700">
            <FolderOpen className="h-4 w-4 text-slate-400" />
            Client Account
            <span className="font-normal text-slate-400">(optional)</span>
          </Label>
          <Select
            value={selectedClientAccount ?? UNASSIGNED_CLIENT}
            onValueChange={(value) => {
              setSelectedClientAccount(value === UNASSIGNED_CLIENT ? null : value)
            }}
          >
            <SelectTrigger className="mt-2 w-full max-w-sm">
              <SelectValue placeholder="Select client account..." />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={UNASSIGNED_CLIENT}>Unassigned</SelectItem>
              {accountsData?.client_accounts.map((account) => (
                <SelectItem key={account.id} value={account.id}>
                  <span className="flex items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: account.colour }}
                    />
                    {account.name}
                  </span>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="mt-2 text-xs text-slate-500">
            Assign this statement to a client account, or leave it unassigned.
          </p>
        </div>
      )}

      {subscriptionLoading && (
        <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
          <Loader2 className="h-4 w-4 animate-spin text-brand-600" />
          Checking your monthly upload limits...
        </div>
      )}

      {!subscriptionLoading && uploadsLimitReached && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-5">
          <div className="flex gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 flex-shrink-0 text-red-600" />
            <div className="min-w-0 flex-1">
              <h2 className="text-sm font-semibold text-red-900">
                Monthly upload limit reached
              </h2>
              <p className="mt-1 text-sm text-red-700">
                You have used {uploadsUsed.toLocaleString()} of{' '}
                {uploadsLimit.toLocaleString()} statement uploads this month.
                Upgrade your plan or wait for your cycle to reset before uploading
                another statement.
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Link
                  href="/pricing"
                  className={cn(buttonVariants({ variant: 'default' }))}
                >
                  View upgrade options
                  <ArrowRight className="ml-2 h-4 w-4" />
                </Link>
                <Link
                  href="/settings/subscription"
                  className={cn(buttonVariants({ variant: 'outline' }))}
                >
                  View usage
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}

      {!subscriptionLoading && !uploadsLimitReached && showPageWarning && (
        <div className="flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" />
          <p>
            You have {pagesRemaining} {pagesRemaining === 1 ? 'page' : 'pages'}{' '}
            remaining this month. Larger statements may exceed your plan limit.
          </p>
        </div>
      )}

      {!subscriptionLoading && !uploadsLimitReached && (
        <DropZone clientAccountId={selectedClientAccount} />
      )}
    </div>
  )
}

export default function UploadPage() {
  return (
    <Suspense fallback={null}>
      <UploadPageContent />
    </Suspense>
  )
}
