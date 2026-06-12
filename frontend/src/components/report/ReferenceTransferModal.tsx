'use client'

import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Progress } from '@/components/ui/progress'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import {
  statementsApi,
  type EligibleReference,
  type ReferenceTransferPreviewResult,
  type TransferPreview,
} from '@/lib/api/statements'
import { cn } from '@/lib/utils'

type Step = 'select-reference' | 'preview' | 'select-transactions'
type PreviewTransaction = TransferPreview['transactions_to_classify'][number]

const EMPTY_PREVIEW_TRANSACTIONS: PreviewTransaction[] = []

interface Props {
  open: boolean
  onClose: () => void
  onApplied: (count: number, referenceLabel: string) => void
  jobId: string
  eligibleReferences: EligibleReference[]
}

function formatDate(value: string) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  return new Intl.DateTimeFormat('en-NG', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(date)
}

function referenceLabel(reference?: EligibleReference, preview?: ReferenceTransferPreviewResult | null) {
  if (preview?.reference_period?.label) return preview.reference_period.label
  if (!reference) return 'previous statement'
  return `${formatDate(reference.period_start)} to ${formatDate(reference.period_end)}`
}

function directionClassName(direction: string) {
  return direction === 'credit'
    ? 'border-green-200 bg-green-50 text-green-700'
    : 'border-red-200 bg-red-50 text-red-700'
}

function groupTransactions(transactions: PreviewTransaction[]) {
  const groups = new Map<string, PreviewTransaction[]>()

  for (const transaction of transactions) {
    const key = transaction.counterparty || 'Unspecified counterparty'
    groups.set(key, [...(groups.get(key) ?? []), transaction])
  }

  return Array.from(groups.entries()).sort((a, b) => b[1].length - a[1].length)
}

function PreviewSkeleton() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-3 w-full" />
      <div className="space-y-2">
        <Skeleton className="h-9 w-full" />
        <Skeleton className="h-9 w-full" />
        <Skeleton className="h-9 w-full" />
        <Skeleton className="h-9 w-full" />
      </div>
    </div>
  )
}

export function ReferenceTransferModal({
  open,
  onClose,
  onApplied,
  jobId,
  eligibleReferences,
}: Props) {
  const [step, setStep] = useState<Step>('select-reference')
  const [selectedReferenceId, setSelectedReferenceId] = useState('')
  const [previewResult, setPreviewResult] = useState<ReferenceTransferPreviewResult | null>(null)
  const [selectedTransactionIds, setSelectedTransactionIds] = useState<Set<string>>(new Set())
  const [loadingPreview, setLoadingPreview] = useState(false)
  const [applying, setApplying] = useState(false)

  const resetState = () => {
    setStep('select-reference')
    setSelectedReferenceId('')
    setPreviewResult(null)
    setSelectedTransactionIds(new Set())
    setLoadingPreview(false)
    setApplying(false)
  }

  const selectedReference = useMemo(
    () => eligibleReferences.find((reference) => reference.job_id === selectedReferenceId),
    [eligibleReferences, selectedReferenceId]
  )

  const preview = previewResult?.preview
  const transactionsToClassify = preview?.transactions_to_classify ?? EMPTY_PREVIEW_TRANSACTIONS
  const groupedTransactions = useMemo(
    () => groupTransactions(transactionsToClassify),
    [transactionsToClassify]
  )
  const selectedCount = selectedTransactionIds.size
  const allSelected = transactionsToClassify.length > 0 && selectedCount === transactionsToClassify.length
  const canApplyPreview = Boolean(previewResult?.meets_threshold && preview?.will_classify_count)

  const handleClose = () => {
    if (applying) return

    resetState()
    onClose()
  }

  const handleOpenChange = (nextOpen: boolean) => {
    if (!nextOpen) handleClose()
  }

  const handleLoadPreview = async () => {
    if (!selectedReferenceId || loadingPreview) return

    setStep('preview')
    setLoadingPreview(true)
    setPreviewResult(null)

    try {
      const result = await statementsApi.getReferenceTransferPreview(jobId, selectedReferenceId)
      setPreviewResult(result)
      setSelectedTransactionIds(
        new Set(
          result.preview.transactions_to_classify
            .map((transaction) => transaction.transaction_id)
            .filter(Boolean)
        )
      )
    } catch (error) {
      setStep('select-reference')
      toast.error(error instanceof Error ? error.message : 'Could not load reference transfer preview')
    } finally {
      setLoadingPreview(false)
    }
  }

  const handleToggleTransaction = (transactionId: string, checked: boolean) => {
    setSelectedTransactionIds((current) => {
      const next = new Set(current)
      if (checked) {
        next.add(transactionId)
      } else {
        next.delete(transactionId)
      }
      return next
    })
  }

  const handleSelectAll = () => {
    setSelectedTransactionIds(
      new Set(transactionsToClassify.map((transaction) => transaction.transaction_id).filter(Boolean))
    )
  }

  const handleDeselectAll = () => {
    setSelectedTransactionIds(new Set())
  }

  const handleApply = async () => {
    if (!selectedReferenceId || selectedTransactionIds.size === 0 || applying) return

    setApplying(true)
    try {
      const result = await statementsApi.applyReferenceTransfer(
        jobId,
        selectedReferenceId,
        Array.from(selectedTransactionIds)
      )
      resetState()
      onClose()
      onApplied(result.pre_classified_count, result.reference_period)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Could not apply reference classifications')
    } finally {
      setApplying(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="flex max-h-[calc(100dvh-1rem)] flex-col overflow-hidden sm:max-w-5xl xl:max-w-6xl">
        <DialogHeader className="shrink-0 pr-8">
          <DialogTitle>
            {step === 'select-reference' ? 'Pre-classify from a previous statement?' : 'Review reference classifications'}
          </DialogTitle>
          <DialogDescription>
            {step === 'select-reference'
              ? 'If you have analysed this account before, we can use those classifications to pre-fill this statement.'
              : `Reference: ${referenceLabel(selectedReference, previewResult)}`}
          </DialogDescription>
        </DialogHeader>

        <div className="min-h-0 flex-1 overflow-y-auto pr-1">
          {step === 'select-reference' && (
            <div className="space-y-3">
              {eligibleReferences.length === 0 ? (
                <div className="rounded-lg border border-dashed border-slate-300/70 bg-slate-50/60 p-6 text-center text-sm text-slate-600">
                  No previous completed statements are eligible for this account.
                </div>
              ) : (
                eligibleReferences.map((reference) => {
                  const selected = reference.job_id === selectedReferenceId
                  return (
                    <button
                      key={reference.job_id}
                      type="button"
                      disabled={applying}
                      onClick={() => setSelectedReferenceId(reference.job_id)}
                      className={cn(
                        'w-full rounded-lg border bg-card p-4 text-left transition hover:border-brand-500 hover:bg-brand-50/50',
                        selected ? 'border-brand-500 bg-brand-50 ring-2 ring-brand-100' : 'border-slate-300/70'
                      )}
                    >
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                        <div className="space-y-1">
                          <p className="font-medium text-slate-900">
                            {formatDate(reference.period_start)} to {formatDate(reference.period_end)}
                          </p>
                          <p className="text-sm text-slate-600">
                            {reference.transaction_count.toLocaleString()} transactions - {reference.platform}
                            {' - '}
                            {reference.account_number}
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant="outline">
                            {reference.months_old === 1 ? '1 month ago' : `${reference.months_old} months ago`}
                          </Badge>
                          {reference.is_stale && (
                            <Badge className="border-amber-200 bg-amber-50 text-amber-800">
                              {reference.months_old} months old
                            </Badge>
                          )}
                        </div>
                      </div>
                    </button>
                  )
                })
              )}
            </div>
          )}

          {step === 'preview' && (
            <div className="space-y-4">
              {loadingPreview || !previewResult || !preview ? (
                <PreviewSkeleton />
              ) : (
                <>
                  <div className="rounded-lg border border-blue-100 bg-blue-50 p-4">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
                      <div>
                        <p className="text-2xl font-semibold text-blue-950">
                          {preview.coverage_pct}% of transactions will be pre-classified
                        </p>
                        <p className="text-sm text-blue-800">
                          {preview.will_classify_count.toLocaleString()} of{' '}
                          {preview.total_transactions.toLocaleString()} transactions have matching reference rules.
                        </p>
                      </div>
                      <Badge className={preview.meets_threshold ? 'bg-blue-600 text-white' : 'bg-amber-100 text-amber-800'}>
                        {preview.meets_threshold ? 'Ready to apply' : 'Below threshold'}
                      </Badge>
                    </div>
                    <Progress value={preview.coverage_pct} className="mt-4" />
                  </div>

                  {!preview.meets_threshold && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                      Coverage is below 20%, so reference transfer is disabled for this statement.
                    </div>
                  )}

                  {previewResult.staleness.is_stale && (
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                      {previewResult.staleness.staleness_message ||
                        `This reference statement is ${previewResult.staleness.months_old} months old.`}
                    </div>
                  )}

                  <div className="overflow-hidden rounded-lg border border-slate-300/70">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Counterparty</TableHead>
                          <TableHead>Direction</TableHead>
                          <TableHead className="text-right">Count</TableHead>
                          <TableHead>New category</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {preview.counterparty_summary.length > 0 ? (
                          preview.counterparty_summary.map((counterparty) => (
                            <TableRow key={`${counterparty.direction}-${counterparty.counterparty_name}`}>
                              <TableCell className="max-w-72 whitespace-normal font-medium text-slate-900">
                                {counterparty.counterparty_name}
                              </TableCell>
                              <TableCell>
                                <Badge variant="outline" className={directionClassName(counterparty.direction)}>
                                  {counterparty.direction}
                                </Badge>
                              </TableCell>
                              <TableCell className="text-right">{counterparty.count.toLocaleString()}</TableCell>
                              <TableCell className="max-w-64 whitespace-normal text-slate-700">
                                -&gt; {counterparty.category_display || 'Unspecified category'}
                              </TableCell>
                            </TableRow>
                          ))
                        ) : (
                          <TableRow>
                            <TableCell colSpan={4} className="py-8 text-center text-sm text-slate-600">
                              No matching counterparties were found.
                            </TableCell>
                          </TableRow>
                        )}
                      </TableBody>
                    </Table>
                  </div>

                  <p className="text-sm text-slate-500">
                    {preview.will_skip_already_classified.toLocaleString()} already classified by you -{' '}
                    {preview.will_skip_deterministic.toLocaleString()} deterministic -{' '}
                    {preview.will_skip_high_confidence.toLocaleString()} high confidence -{' '}
                    {preview.will_skip_no_match.toLocaleString()} no match
                  </p>
                </>
              )}
            </div>
          )}

          {step === 'select-transactions' && preview && (
            <div className="space-y-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <p className="text-sm text-slate-600">
                  {selectedCount.toLocaleString()} of {transactionsToClassify.length.toLocaleString()} transactions selected
                </p>
                <div className="flex gap-2">
                  <Button variant="outline" size="sm" disabled={applying || allSelected} onClick={handleSelectAll}>
                    Select All
                  </Button>
                  <Button variant="outline" size="sm" disabled={applying || selectedCount === 0} onClick={handleDeselectAll}>
                    Deselect All
                  </Button>
                </div>
              </div>

              <div className="space-y-3 pr-1">
                {groupedTransactions.map(([counterparty, transactions]) => (
                  <div key={counterparty} className="rounded-lg border border-slate-300/70">
                    <div className="border-b bg-slate-100/70 px-3 py-2">
                      <p className="text-sm font-medium text-slate-900">{counterparty}</p>
                      <p className="text-xs text-slate-500">{transactions.length.toLocaleString()} matching transactions</p>
                    </div>
                    <div className="divide-y divide-slate-100">
                      {transactions.map((transaction) => (
                        <label
                          key={transaction.transaction_id}
                          className={cn(
                            'grid cursor-pointer gap-3 px-3 py-3 text-sm sm:grid-cols-[auto_7rem_1fr]',
                            applying && 'cursor-not-allowed opacity-60'
                          )}
                        >
                          <input
                            type="checkbox"
                            checked={selectedTransactionIds.has(transaction.transaction_id)}
                            disabled={applying}
                            onChange={(event) => handleToggleTransaction(transaction.transaction_id, event.target.checked)}
                            className="mt-1 h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                          />
                          <span className="text-slate-500">{transaction.date || '-'}</span>
                          <span className="min-w-0 space-y-1">
                            <span className="block break-words font-medium text-slate-900">
                              {transaction.description || 'No description'}
                            </span>
                            <span className="block text-xs text-slate-500">
                              {transaction.current_category || 'Unresolved'} -&gt;{' '}
                              <span className="font-medium text-slate-700">
                                {transaction.new_category_display || transaction.new_category}
                              </span>
                            </span>
                          </span>
                        </label>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <DialogFooter className="shrink-0 gap-2 sm:justify-between">
          {step === 'select-reference' ? (
            <>
              <Button variant="outline" disabled={applying} onClick={handleClose}>
                No thanks, skip
              </Button>
              <Button disabled={!selectedReferenceId || loadingPreview || applying} onClick={handleLoadPreview}>
                Preview
              </Button>
            </>
          ) : step === 'preview' ? (
            <>
              <Button variant="outline" disabled={loadingPreview || applying} onClick={() => setStep('select-reference')}>
                Back
              </Button>
              <Button
                disabled={loadingPreview || applying || !canApplyPreview}
                onClick={() => setStep('select-transactions')}
              >
                Select which to apply
              </Button>
            </>
          ) : (
            <>
              <Button variant="outline" disabled={applying} onClick={() => setStep('preview')}>
                Back
              </Button>
              <Button disabled={applying || selectedCount === 0} onClick={handleApply}>
                {applying ? 'Applying...' : `Apply to ${selectedCount.toLocaleString()} transactions`}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
