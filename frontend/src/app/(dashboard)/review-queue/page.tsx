'use client'

import { useCallback, useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertCircle, CheckCircle2, Download, Inbox, SortAsc } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { toast } from 'sonner'
import { QueueClientFilter } from '@/components/review-queue/QueueClientFilter'
import { QueueGroupCard } from '@/components/review-queue/QueueGroupCard'
import { ClassifyModal } from '@/components/transactions/ClassifyModal'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { reviewQueueApi, type QueueItem } from '@/lib/api/statements'
import { subscriptionsApi } from '@/lib/api/subscriptions'

type QueueSort = 'amount_desc' | 'date_asc' | 'date_desc'

function normalizeIdentity(value: string | null) {
  return String(value ?? '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
}

function similarityKey(item: QueueItem) {
  const counterparty = normalizeIdentity(item.counterparty_name)
  if (!counterparty) return null
  return `${counterparty}:${normalizeIdentity(item.counterparty_bank)}:${item.direction}`
}

function queueItemToClassifyTransaction(item: QueueItem) {
  return {
    transaction_id: item.transaction_id,
    date: item.trans_date ?? '',
    description: item.description_raw ?? '',
    credit: item.credit,
    debit: item.debit,
    counterparty_name: item.counterparty_name,
    counterparty_bank: item.counterparty_bank,
    counterparty_account: null,
    accounting_category: item.current_category,
    category_display: item.current_category,
    requires_user_review: true,
    review_reason: null,
    source_index: null,
    note: item.classification_note ?? '',
    direction: item.direction,
    transaction_type: item.transaction_type,
  }
}

function isFeatureDenied(error: unknown) {
  const response = (error as {
    response?: {
      status?: number
      data?: { detail?: { code?: string } }
    }
  })?.response

  return (
    response?.status === 403
    && response.data?.detail?.code === 'FEATURE_NOT_ON_PLAN'
  )
}

function UpgradePrompt() {
  const router = useRouter()

  return (
    <div className="flex min-h-[70vh] items-center justify-center">
      <div className="max-w-md text-center">
        <div className="mx-auto mb-5 flex h-14 w-14 items-center justify-center rounded-lg bg-brand-50">
          <Inbox className="h-7 w-7 text-brand-600" />
        </div>
        <h1 className="text-2xl font-bold text-slate-900">Review Queue</h1>
        <p className="mt-3 text-sm leading-6 text-slate-500">
          See all unresolved transactions across every client in one place.
          Classify them without switching between client accounts.
        </p>
        <Button className="mt-7" onClick={() => router.push('/pricing')}>
          Upgrade to Practice Plan
        </Button>
      </div>
    </div>
  )
}

export default function ReviewQueuePage() {
  const queryClient = useQueryClient()
  const [selectedClient, setSelectedClient] = useState('all')
  const [sortBy, setSortBy] = useState<QueueSort>('amount_desc')
  const [classifyingItem, setClassifyingItem] = useState<QueueItem | null>(null)
  const [isExporting, setIsExporting] = useState(false)

  const { data: subscription, isLoading: subscriptionLoading } = useQuery({
    queryKey: ['subscription-me'],
    queryFn: subscriptionsApi.getMe,
    staleTime: 5 * 60 * 1000,
  })
  const reviewQueueEnabled = subscription?.features.review_queue === true

  const {
    data,
    isLoading: queueLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ['review-queue', selectedClient, sortBy],
    queryFn: () => reviewQueueApi.getQueue({
      clientAccountId: selectedClient === 'all' ? undefined : selectedClient,
      sortBy,
    }),
    enabled: reviewQueueEnabled,
    refetchInterval: 60_000,
  })

  const allItems = useMemo(
    () => data?.groups.flatMap((group) => group.items) ?? [],
    [data?.groups]
  )

  const selectedSimilarityKey = classifyingItem ? similarityKey(classifyingItem) : null
  const similarTransactionIds = useMemo(() => {
    if (!classifyingItem?.transaction_id) return []
    if (!selectedSimilarityKey) return [classifyingItem.transaction_id]

    return allItems
      .filter((item) => similarityKey(item) === selectedSimilarityKey)
      .map((item) => item.transaction_id)
      .filter(Boolean)
  }, [allItems, classifyingItem, selectedSimilarityKey])

  const handleClassified = useCallback(() => {
    setClassifyingItem(null)
    queryClient.invalidateQueries({ queryKey: ['review-queue'] })
    queryClient.invalidateQueries({ queryKey: ['subscription-me'] })
    queryClient.invalidateQueries({ queryKey: ['subscription'] })
  }, [queryClient])

  const handleExport = async () => {
    setIsExporting(true)
    try {
      await reviewQueueApi.exportCSV(
        selectedClient === 'all' ? undefined : selectedClient
      )
    } catch (exportError) {
      toast.error(exportError instanceof Error ? exportError.message : 'Could not export review queue')
    } finally {
      setIsExporting(false)
    }
  }

  if (subscriptionLoading) {
    return (
      <div className="space-y-6">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-2">
            <Skeleton className="h-8 w-48" />
            <Skeleton className="h-4 w-72" />
          </div>
          <Skeleton className="h-9 w-60" />
        </div>
        <div className="flex gap-6">
          <Skeleton className="hidden h-72 w-56 rounded-lg md:block" />
          <div className="flex-1 space-y-4">
            {Array.from({ length: 3 }).map((_, index) => (
              <Skeleton key={index} className="h-48 rounded-lg" />
            ))}
          </div>
        </div>
      </div>
    )
  }

  if (!reviewQueueEnabled || isFeatureDenied(error)) {
    return <UpgradePrompt />
  }

  if (error) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-8 text-center">
        <AlertCircle className="mx-auto mb-3 h-8 w-8 text-slate-400" />
        <h1 className="text-lg font-semibold text-slate-900">Could not load review queue</h1>
        <p className="mt-2 text-sm text-slate-500">
          Try again. If this continues, check that the backend is running.
        </p>
        <Button variant="outline" className="mt-5" onClick={() => refetch()}>
          Retry
        </Button>
      </div>
    )
  }

  const isLoading = queueLoading

  if (!isLoading && data?.total === 0) {
    return (
      <div className="flex min-h-[70vh] items-center justify-center">
        <div className="max-w-sm text-center">
          <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-green-50">
            <CheckCircle2 className="h-8 w-8 text-green-500" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900">All caught up</h1>
          <p className="mt-2 text-sm leading-6 text-slate-500">
            All transactions across all your clients are classified. Your reports are ready.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Review Queue</h1>
          <p className="mt-1 text-sm text-slate-500">
            {isLoading
              ? 'Loading transactions that need review...'
              : `${(data?.total ?? 0).toLocaleString()} transactions need your attention`}
          </p>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <Select value={sortBy} onValueChange={(value) => setSortBy(value as QueueSort)}>
            <SelectTrigger className="w-full sm:w-48">
              <SortAsc className="h-4 w-4 text-slate-400" />
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="amount_desc">Largest amount first</SelectItem>
              <SelectItem value="date_asc">Oldest first</SelectItem>
              <SelectItem value="date_desc">Newest first</SelectItem>
            </SelectContent>
          </Select>

          <Button
            variant="outline"
            onClick={handleExport}
            disabled={isExporting || isLoading}
          >
            <Download className="h-4 w-4" />
            {isExporting ? 'Exporting...' : 'Export CSV'}
          </Button>
        </div>
      </div>

      <div className="flex flex-col gap-6 md:flex-row">
        <aside className="md:w-56 md:flex-shrink-0">
          <QueueClientFilter
            clientCounts={data?.client_counts ?? []}
            selected={selectedClient}
            total={data?.total ?? 0}
            onSelect={setSelectedClient}
          />
        </aside>

        <div className="min-w-0 flex-1 space-y-4">
          {isLoading ? (
            Array.from({ length: 3 }).map((_, index) => (
              <Skeleton key={index} className="h-48 rounded-lg" />
            ))
          ) : (
            data?.groups.map((group) => (
              <QueueGroupCard
                key={group.client_account_id}
                group={group}
                onClassify={setClassifyingItem}
              />
            ))
          )}
        </div>
      </div>

      {classifyingItem && (
        <ClassifyModal
          key={classifyingItem.transaction_id}
          jobId={classifyingItem.job_id}
          transaction={queueItemToClassifyTransaction(classifyingItem) as never}
          similarCount={Math.max(similarTransactionIds.length, 1)}
          similarTransactionIds={similarTransactionIds}
          open={classifyingItem !== null}
          onOpenChange={(open) => {
            if (!open) setClassifyingItem(null)
          }}
          onSuccess={handleClassified}
        />
      )}
    </div>
  )
}
