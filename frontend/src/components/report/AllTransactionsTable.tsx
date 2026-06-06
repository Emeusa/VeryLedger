'use client'

import { useMemo, useState, useTransition } from 'react'
import { useRouter } from 'next/navigation'
import { CheckCircle2, Search, SlidersHorizontal, X } from 'lucide-react'

import { ClassifyModal } from '@/components/transactions/ClassifyModal'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import type { CashFlowStatement } from '@/lib/types/report'
import type { Transaction } from '@/lib/types/statement'
import { formatNaira } from '@/lib/utils/currency'

type ModalTransaction = CashFlowStatement['unresolved']['transactions'][number]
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

function directionOf(transaction: Transaction) {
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
  return <Badge className="border-slate-200 bg-slate-50 text-slate-600" variant="outline">Auto</Badge>
}

export function AllTransactionsTable({ jobId, transactions }: AllTransactionsTableProps) {
  const router = useRouter()
  const [isPending, startTransition] = useTransition()
  const [query, setQuery] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [direction, setDirection] = useState<DirectionFilter>('all')
  const [selected, setSelected] = useState<Transaction | null>(null)
  const [classified, setClassified] = useState<Set<string>>(() => new Set())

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

  const markClassified = (affectedTransactionIds: string[]) => {
    setClassified((current) => {
      const next = new Set(current)
      for (const transactionId of affectedTransactionIds) {
        next.add(transactionId)
      }
      return next
    })
    const refreshReport = () => startTransition(() => router.refresh())
    refreshReport()
    window.setTimeout(refreshReport, 1500)
    window.setTimeout(refreshReport, 4000)
  }

  return (
    <Card className="rounded-lg border border-slate-200 bg-white">
      <CardHeader className="gap-2">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <CardTitle>All transactions</CardTitle>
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
      </CardHeader>
      <CardContent className="space-y-4">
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
              className="h-8 w-full rounded-lg border border-slate-200 bg-white pl-9 pr-3 text-sm text-slate-700 outline-none transition-colors focus:border-blue-500"
              aria-label="Direction"
            >
              <option value="all">All directions</option>
              <option value="credit">Credits</option>
              <option value="debit">Debits</option>
            </select>
          </div>
        </div>

        <div className="overflow-hidden rounded-lg border border-slate-200">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Date</TableHead>
                  <TableHead>Description</TableHead>
                  <TableHead>Account details</TableHead>
                  <TableHead>Direction</TableHead>
                  <TableHead className="text-right">Amount</TableHead>
                  <TableHead>Category</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredTransactions.length > 0 ? (
                  filteredTransactions.map((transaction) => {
                    const isCredit = directionOf(transaction) === 'credit'
                    const amount = amountOf(transaction)
                    const isClassified = classified.has(transaction.transaction_id)
                    const canClassify = transaction.requires_user_review && !isClassified
                    return (
                      <TableRow key={transaction.transaction_id}>
                        <TableCell className="whitespace-nowrap text-slate-600">
                          {transactionDate(transaction.trans_date) || '-'}
                        </TableCell>
                        <TableCell className="max-w-96 whitespace-normal">
                          <p className="font-medium text-slate-900">{transaction.description_raw || '-'}</p>
                          {transaction.reference && (
                            <p className="mt-1 text-xs text-slate-500">Ref: {transaction.reference}</p>
                          )}
                        </TableCell>
                        <TableCell className="max-w-64 whitespace-normal text-sm text-slate-600">
                          <p>{transaction.counterparty_name || '-'}</p>
                          <p className="text-xs text-slate-500">
                            {[transaction.counterparty_bank, transaction.counterparty_account].filter(Boolean).join(' - ') || '-'}
                          </p>
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant="outline"
                            className={isCredit
                              ? 'border-green-200 bg-green-50 text-green-700'
                              : 'border-red-200 bg-red-50 text-red-700'}
                          >
                            {directionOf(transaction)}
                          </Badge>
                        </TableCell>
                        <TableCell className={isCredit ? 'text-right font-medium text-green-700' : 'text-right font-medium text-red-700'}>
                          {formatNaira(amount)}
                        </TableCell>
                        <TableCell className="max-w-52 whitespace-normal text-sm text-slate-700">
                          {transaction.category_display || transaction.accounting_category || 'Unclassified'}
                        </TableCell>
                        <TableCell>{isClassified ? (
                          <span className="inline-flex items-center gap-1 text-sm font-medium text-green-700">
                            <CheckCircle2 className="h-4 w-4" />
                            Classified
                          </span>
                        ) : statusBadge(transaction)}</TableCell>
                        <TableCell className="text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={isPending || !canClassify}
                            onClick={() => setSelected(transaction)}
                          >
                            Classify
                          </Button>
                        </TableCell>
                      </TableRow>
                    )
                  })
                ) : (
                  <TableRow>
                    <TableCell colSpan={8} className="px-4 py-10 text-center text-sm text-slate-600">
                      No transactions match these filters.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>
        </div>

        {selected && (
          <ClassifyModal
            key={selected.transaction_id}
            jobId={jobId}
            transaction={toModalTransaction(selected)}
            similarCount={Math.max(similarTransactionIds.length, 1)}
            similarTransactionIds={similarTransactionIds}
            open={selected !== null}
            onOpenChange={(open) => {
              if (!open) setSelected(null)
            }}
            onSuccess={markClassified}
          />
        )}
      </CardContent>
    </Card>
  )
}
