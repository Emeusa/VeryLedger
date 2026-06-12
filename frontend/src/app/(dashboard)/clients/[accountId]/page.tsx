'use client'

import { useQuery, useQueryClient } from '@tanstack/react-query'
import { formatDistanceToNow } from 'date-fns'
import { ArrowLeft, FolderOpen, Upload } from 'lucide-react'
import { useParams, useRouter } from 'next/navigation'
import { useEffect } from 'react'
import { StatusBadge } from '@/components/shared/StatusBadge'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { clientAccountsApi, type ClientAccount } from '@/lib/api/statements'
import { Features, useFeatureFlags } from '@/lib/context/FeatureFlagContext'
import type { StatementJob } from '@/lib/types/statement'

const BUSINESS_TYPE_LABELS: Record<string, string> = {
  retail: 'Retail',
  service: 'Service',
  manufacturing: 'Manufacturing',
  hospitality: 'Hospitality',
  agriculture: 'Agriculture',
  technology: 'Technology',
  healthcare: 'Healthcare',
  education: 'Education',
  construction: 'Construction',
  logistics: 'Logistics',
  other: 'Other',
}

function reportTitle(job: StatementJob) {
  return job.report_name?.trim() || job.filename
}

function platformLabel(platform: StatementJob['platform']) {
  if (!platform) return null
  return platform.charAt(0).toUpperCase() + platform.slice(1)
}

export default function ClientAccountDetailPage() {
  const { accountId } = useParams<{ accountId: string }>()
  const router = useRouter()
  const queryClient = useQueryClient()
  const { isLoading: flagsLoading, isEnabled } = useFeatureFlags()
  const isEnabledForClientAccounts = isEnabled(Features.CLIENT_ACCOUNTS)

  useEffect(() => {
    if (!flagsLoading && !isEnabledForClientAccounts) {
      router.replace('/dashboard')
    }
  }, [flagsLoading, isEnabledForClientAccounts, router])

  const { data: account, isLoading: accountLoading } = useQuery({
    queryKey: ['client-account', accountId],
    queryFn: () => clientAccountsApi.get(accountId),
    enabled: isEnabledForClientAccounts && Boolean(accountId),
    initialData: () => {
      const clientLists = queryClient.getQueriesData<{
        client_accounts: ClientAccount[]
      }>({ queryKey: ['client-accounts'] })

      for (const [, cachedList] of clientLists) {
        const cachedAccount = cachedList?.client_accounts?.find(
          (candidate) => candidate.id === accountId
        )
        if (cachedAccount) return cachedAccount
      }

      return undefined
    },
    staleTime: 60 * 1000,
  })

  const { data: jobsData, isLoading: jobsLoading } = useQuery({
    queryKey: ['client-account-jobs', accountId],
    queryFn: () => clientAccountsApi.listJobs(accountId),
    enabled: isEnabledForClientAccounts && Boolean(accountId),
    staleTime: 30 * 1000,
  })

  if (flagsLoading || !isEnabledForClientAccounts) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-5 w-28" />
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-4">
            <Skeleton className="h-12 w-12 rounded-lg" />
            <div className="space-y-2">
              <Skeleton className="h-8 w-64" />
              <Skeleton className="h-4 w-72" />
            </div>
          </div>
          <Skeleton className="h-8 w-36" />
        </div>
        <Skeleton className="h-64 rounded-lg" />
      </div>
    )
  }

  const jobs = jobsData?.jobs ?? []

  return (
    <div className="space-y-6">
      <button
        type="button"
        onClick={() => router.push('/clients')}
        className="flex items-center gap-2 text-sm font-medium text-slate-500 transition-colors hover:text-slate-900"
      >
        <ArrowLeft className="h-4 w-4" />
        All Clients
      </button>

      {accountLoading ? (
        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-4">
            <Skeleton className="h-12 w-12 rounded-lg" />
            <div className="space-y-2">
              <Skeleton className="h-8 w-64" />
              <Skeleton className="h-4 w-72" />
            </div>
          </div>
          <Skeleton className="h-8 w-36" />
        </div>
      ) : account ? (
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex min-w-0 items-center gap-4">
            <div
              className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg"
              style={{ backgroundColor: `${account.colour}1A` }}
            >
              <FolderOpen className="h-6 w-6" style={{ color: account.colour }} />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-2xl font-bold text-slate-900">{account.name}</h1>
              <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
                {account.business_type && (
                  <span>{BUSINESS_TYPE_LABELS[account.business_type] ?? account.business_type}</span>
                )}
                {account.contact_name && <span>Contact: {account.contact_name}</span>}
                {account.cac_number && <span>CAC: {account.cac_number}</span>}
              </div>
            </div>
          </div>

          <Button onClick={() => router.push(`/upload?client=${accountId}`)}>
            <Upload className="h-4 w-4" />
            Upload Statement
          </Button>
        </div>
      ) : (
        <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
          <p className="text-sm font-medium text-slate-900">Client account not found</p>
          <Button variant="outline" className="mt-4" onClick={() => router.push('/clients')}>
            Back to Clients
          </Button>
        </div>
      )}

      <section className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 sm:px-6">
          <h2 className="text-sm font-semibold text-slate-900">
            Statements ({jobsData?.total ?? 0})
          </h2>
        </div>

        {jobsLoading && (
          <div className="divide-y divide-slate-100">
            {Array.from({ length: 3 }).map((_, index) => (
              <div key={index} className="px-4 py-4 sm:px-6">
                <Skeleton className="h-5 w-2/3" />
                <Skeleton className="mt-2 h-4 w-1/2" />
              </div>
            ))}
          </div>
        )}

        {!jobsLoading && jobs.length === 0 && (
          <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
            <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-lg bg-slate-100">
              <Upload className="h-6 w-6 text-slate-500" />
            </div>
            <p className="text-sm font-medium text-slate-900">No statements yet</p>
            <p className="mt-1 max-w-sm text-sm text-slate-500">
              Upload a statement to start building reports for this client.
            </p>
          </div>
        )}

        {!jobsLoading && jobs.length > 0 && (
          <div className="divide-y divide-slate-100">
            {jobs.map((job) => {
              const title = reportTitle(job)
              const hasCustomName = title !== job.filename
              const platform = platformLabel(job.platform)
              const rowIsClickable = job.status === 'completed'

              return (
                <button
                  key={job.job_id}
                  type="button"
                  disabled={!rowIsClickable}
                  onClick={() => router.push(`/reports/${job.job_id}`)}
                  className="flex w-full items-center justify-between gap-4 px-4 py-4 text-left transition-colors enabled:hover:bg-slate-50 disabled:cursor-default sm:px-6"
                >
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-slate-900">
                      {title}
                    </span>
                    {hasCustomName && (
                      <span className="mt-0.5 block truncate text-xs text-slate-500">
                        {job.filename}
                      </span>
                    )}
                    <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
                      <span>{formatDistanceToNow(new Date(job.created_at), { addSuffix: true })}</span>
                      {platform && <span>{platform}</span>}
                      {typeof job.transaction_count === 'number' && (
                        <span>{job.transaction_count.toLocaleString()} transactions</span>
                      )}
                    </span>
                  </span>

                  <span className="flex shrink-0 items-center gap-3">
                    {job.reconciliation_status && (
                      <span className="hidden text-xs font-medium text-slate-500 sm:inline">
                        {job.reconciliation_status}
                      </span>
                    )}
                    <StatusBadge status={job.status} />
                  </span>
                </button>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}
