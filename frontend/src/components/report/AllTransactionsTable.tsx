'use client'

import { useMemo, useState, useTransition } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useRouter } from 'next/navigation'
import { Search, SlidersHorizontal, X } from 'lucide-react'

import { ClassifyModal } from '@/components/transactions/ClassifyModal'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { subscriptionsApi } from '@/lib/api/subscriptions'
import type { CashFlowStatement } from '@/lib/types/report'
import type { Transaction } from '@/lib/types/statement'
import { cn } from '@/lib/utils/classNames'
import { formatNaira } from '@/lib/utils/currency'

type ModalTransaction = CashFlowStatement['unresolved']['transactions'][number] & {
  category_display?: string | null
  category_subgroup?: string | null
  requires_user_review?: boolean | null
}
type DirectionFilter = 'all' | 'credit' | 'debit'

interface AllTransactionsTableProps {
  jobId: string
  transactions: Transaction[]
}

function normalize(value: unknown) {
  return String(value ?? '').toLowerCase().replace(/\s+/g, ' ').trim()
}

function digitsOnly(value: unknown) {
  return String(value ?? '').replace(/\D+/g, '')
}

function transactionDate(value: string | null | undefined) {
  return value?.match(/\d{4}-\d{2}-\d{2}/)?.[0] ?? ''
}

function directionOf(transaction: Transaction): 'credit' | 'debit' {
  if (transaction.direction === 'credit' || transaction.direction === 'debit') {
    return transaction.direction
  }
  return Number(transaction.credit || 0) > 0 ? 'credit' : 'debit'
}

function amountOf(transaction: Transaction) {
  return directionOf(transaction) === 'credit'
    ? Number(transaction.credit || 0)
    : Number(transaction.debit || 0)
}

function signedAmountOf(transaction: Transaction) {
  const amount = amountOf(transaction)
  return directionOf(transaction) === 'credit' ? amount : -amount
}

function similarityKey(transaction: Transaction) {
  const direction = directionOf(transaction)
  const account = digitsOnly(transaction.counterparty_account)
  if (account) return `account:${account}:${direction}`

  const name = normalize(transaction.counterparty_name)
  if (!name) return null

  return `name:${name}:${normalize(transaction.counterparty_bank)}:${direction}`
}

function searchableText(transaction: Transaction) {
  const amount = amountOf(transaction)
  const signedAmount = signedAmountOf(transaction)

  return normalize([
    transaction.trans_date,
    transaction.value_date,
    transaction.description_raw,
    transaction.counterparty_name,
    transaction.counterparty_bank,
    transaction.counterparty_account,
    transaction.transaction_type,
    transaction.accounting_category,
    transaction.category_display,
    transaction.category_group,
    transaction.category_subgroup,
    transaction.reference,
    transaction.channel,
    amount,
    signedAmount,
    amount.toFixed(2),
    signedAmount.toFixed(2),
    amount.toLocaleString('en-NG'),
    signedAmount.toLocaleString('en-NG'),
    formatNaira(amount),
    formatNaira(signedAmount),
  ].join(' '))
}

function toModalTransaction(transaction: Transaction): ModalTransaction {
  return {
    transaction_id: transaction.transaction_id,
    date: transactionDate(transaction.trans_date),
    description: transaction.description_raw || '-',
    credit: Number(transaction.credit || 0),
    debit: Number(transaction.debit || 0),
    direction: transaction.direction,
    transaction_type: transaction.transaction_type,
    counterparty_name: transaction.counterparty_name,
    counterparty_bank: transaction.counterparty_bank,
    counterparty_account: transaction.counterparty_account ?? null,
    accounting_category: transaction.accounting_category,
    category_display: transaction.category_display,
    category_subgroup: transaction.category_subgroup,
    requires_user_review: transaction.requires_user_review,
    review_reason: null,
    source_index: transaction.source_index ?? null,
    note: transaction.classification_note || '',
  }
}

function statusBadge(transaction: Transaction) {
  if (transaction.requires_user_review) {
    return <Badge className="border-orange-200 bg-orange-50 text-orange-700" variant="outline">Needs review</Badge>
  }
  if (transaction.user_classified || transaction.review_status === 'reviewed') {
    return <Badge className="border-green-200 bg-green-50 text-green-700" variant="outline">Reviewed</Badge>
  }
  if (transaction.pre_classified_from_reference) {
    return <Badge className="border-blue-200 bg-blue-50 text-blue-700" variant="outline">Reference</Badge>
  }
  return <Badge className="border-slate-300 bg-slate-100 text-slate-600" variant="outline">Auto</Badge>
}

function DirectionBadge({ direction }: { direction: 'credit' | 'debit' }) {
  return (
    <Badge
      variant="outline"
      className={direction === 'credit'
        ? 'border-green-200 bg-green-50 text-green-700'
        : 'border-red-200 bg-red-50 text-red-700'}
    >
      {direction}
    </Badge>
  )
}

export function AllTransactionsTable({ jobId, transactions }: AllTransactionsTableProps) {
  const router = useRouter()
  const [isPending, startTransition] = useTransition()
  const [query, setQuery] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [direction, setDirection] = useState<DirectionFilter>('all')
  const [selected, setSelected] = useState<Transaction | null>(null)
  const { data: subscription } = useQuery({
    queryKey: ['subscription-me'],
    queryFn: subscriptionsApi.getMe,
    staleTime: 5 * 60 * 1000,
  })
  const canEditClassifications = subscription?.features.classification_edit === true

  const filteredTransactions = useMemo(() => {
    const search = normalize(query)

    return transactions.filter((transaction) => {
      const txDate = transactionDate(transaction.trans_date)
      if (dateFrom && (!txDate || txDate < dateFrom)) return false
      if (dateTo && (!txDate || txDate > dateTo)) return false
      if (direction !== 'all' && directionOf(transaction) !== direction) return false
      if (search && !searchableText(transaction).includes(search)) return false
      return true
    })
  }, [dateFrom, dateTo, direction, query, transactions])

  const selectedSimilarityKey = selected ? similarityKey(selected) : null
  const similarTransactionIds = selectedSimilarityKey
    ? transactions
        .filter((transaction) => (
          transaction.requires_user_review &&
          similarityKey(transaction) === selectedSimilarityKey
        ))
        .map((transaction) => transaction.transaction_id)
        .filter(Boolean)
    : []

  const clearFilters = () => {
    setQuery('')
    setDateFrom('')
    setDateTo('')
    setDirection('all')
  }

  const hasFilters = Boolean(query || dateFrom || dateTo || direction !== 'all')

  const renderRow = (transaction: Transaction) => {
    const txDirection = directionOf(transaction)
    const isCredit = txDirection === 'credit'
    const amount = amountOf(transaction)
    const isReviewable = Boolean(transaction.requires_user_review)
    const isEditAction = !isReviewable
    const editBlocked = isEditAction && !canEditClassifications
    const actionLabel = isReviewable ? 'Classify' : 'Edit'
    const category = transaction.category_display || transaction.accounting_category || 'Unclassified'
    const accountDetails = [transaction.counterparty_bank, transaction.counterparty_account].filter(Boolean).join(' - ')

    return (
      <div
        key={transaction.transaction_id}
        className="grid min-w-0 gap-3 border-b border-slate-200/80 px-3 py-4 last:border-b-0 lg:grid-cols-[6.5rem_minmax(0,2.4fr)_minmax(0,1.15fr)_minmax(8rem,0.9fr)_8rem_5.5rem] lg:items-start"
      >
        <div className="text-sm text-slate-600">
          <span className="font-medium lg:font-normal">{transactionDate(transaction.trans_date) || '-'}</span>
        </div>

        <div className="min-w-0 space-y-1">
          <p className="max-w-full break-words text-sm font-semibold leading-6 text-slate-950 [overflow-wrap:anywhere]">
            {transaction.description_raw || '-'}
          </p>
          {transaction.reference && (
            <p className="max-w-full break-words text-xs leading-5 text-slate-500 [overflow-wrap:anywhere]">
              Ref: {transaction.reference}
            </p>
          )}
        </div>

        <div className="min-w-0 text-sm text-slate-600">
          <p className="break-words font-medium text-slate-800 [overflow-wrap:anywhere]">
            {transaction.counterparty_name || '-'}
          </p>
          <p className="mt-1 break-words text-xs leading-5 text-slate-500 [overflow-wrap:anywhere]">
            {accountDetails || '-'}
          </p>
        </div>

        <div className="min-w-0 space-y-2">
          <DirectionBadge direction={txDirection} />
          <p className="break-words text-sm leading-5 text-slate-700 [overflow-wrap:anywhere]">
            {category}
          </p>
          <div>
            {statusBadge(transaction)}
          </div>
        </div>

        <div className={cn(
          'text-left text-sm font-semibold lg:text-right',
          isCredit ? 'text-green-700' : 'text-red-700'
        )}>
          {formatNaira(amount)}
        </div>

        <div className="lg:text-right">
          <Button
            size="sm"
            variant="outline"
            disabled={isPending || !transaction.transaction_id || editBlocked}
            onClick={() => setSelected(transaction)}
            className="w-full sm:w-auto"
            title={editBlocked ? 'Upgrade to Business or Practice to edit classified transactions' : undefined}
          >
            {editBlocked ? 'Upgrade to edit' : actionLabel}
          </Button>
        </div>
      </div>
    )
  }

  const refreshAfterClassification = () => {
    startTransition(() => router.refresh())
  }

  return (
    <section className="w-full min-w-0">
      <div className="border-b border-slate-300/70 py-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-950">All transactions</h2>
            <p className="mt-1 text-sm text-slate-500">
              Showing {filteredTransactions.length.toLocaleString()} of {transactions.length.toLocaleString()} transactions.
            </p>
          </div>
          {hasFilters && (
            <Button variant="outline" size="sm" onClick={clearFilters}>
              <X className="mr-2 h-4 w-4" />
              Clear filters
            </Button>
          )}
        </div>
      </div>
      <div className="space-y-3 py-3">
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_160px_160px_150px]">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search account details, amount, category, reference..."
              className="pl-9"
            />
          </div>
          <Input
            type="date"
            value={dateFrom}
            onChange={(event) => setDateFrom(event.target.value)}
            aria-label="Start date"
          />
          <Input
            type="date"
            value={dateTo}
            onChange={(event) => setDateTo(event.target.value)}
            aria-label="End date"
          />
          <div className="relative">
            <SlidersHorizontal className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <select
              value={direction}
              onChange={(event) => setDirection(event.target.value as DirectionFilter)}
              className="h-8 w-full rounded-lg border border-slate-300 bg-card pl-9 pr-3 text-sm text-slate-700 outline-none transition-colors focus:border-blue-500"
              aria-label="Direction"
            >
              <option value="all">All directions</option>
              <option value="credit">Credits</option>
              <option value="debit">Debits</option>
            </select>
          </div>
        </div>

        <div className="w-full min-w-0 border-y border-slate-300/70 bg-card">
          <div className="hidden border-b border-slate-300/70 bg-slate-100/70 px-3 py-3 text-xs font-semibold uppercase tracking-wide text-slate-600 lg:grid lg:grid-cols-[6.5rem_minmax(0,2.4fr)_minmax(0,1.15fr)_minmax(8rem,0.9fr)_8rem_5.5rem]">
            <span>Date</span>
            <span>Transaction details</span>
            <span>Account / counterparty</span>
            <span>Classification</span>
            <span className="text-right">Amount</span>
            <span className="text-right">Action</span>
          </div>

          {filteredTransactions.length > 0 ? (
            <div>{filteredTransactions.map(renderRow)}</div>
          ) : (
            <div className="px-3 py-10 text-center text-sm text-slate-600">
              No transactions match these filters.
            </div>
          )}
        </div>

        {selected && (
          <ClassifyModal
            key={selected.transaction_id}
            jobId={jobId}
            transaction={toModalTransaction(selected)}
            similarCount={Math.max(similarTransactionIds.length, 1)}
            similarTransactionIds={similarTransactionIds}
            mode={
              selected.requires_user_review
                ? 'classify'
                : 'edit'
            }
            open={selected !== null}
            onOpenChange={(open) => {
              if (!open) setSelected(null)
            }}
            onSuccess={refreshAfterClassification}
          />
        )}
      </div>
    </section>
  )
}
