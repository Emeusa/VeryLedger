'use client'

import { useState, useTransition } from 'react'
import { useRouter } from 'next/navigation'
import { CheckCircle2, TriangleAlert } from 'lucide-react'
import type { CashFlowStatement } from '@/lib/types/report'
import { ClassifyModal } from '@/components/transactions/ClassifyModal'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { formatNaira } from '@/lib/utils/currency'
import type { Transaction } from '@/lib/types/statement'

type Unresolved = CashFlowStatement['unresolved']
type UnresolvedTransaction = Unresolved['transactions'][number]
type HydratedUnresolvedTransaction = UnresolvedTransaction & {
  requires_user_review?: boolean
}

function normalizeIdentity(value: string | null) {
  return String(value ?? '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
}

function digitsOnly(value: string | null) {
  return String(value ?? '').replace(/\D+/g, '')
}

function transactionKey(transaction: UnresolvedTransaction, index: number) {
  return transaction.transaction_id || `${transaction.date}-${transaction.description}-${index}`
}

function directionOf(transaction: UnresolvedTransaction) {
  if (transaction.direction === 'credit' || transaction.direction === 'debit') return transaction.direction
  return transaction.credit > 0 ? 'credit' : 'debit'
}

function similarityKey(transaction: UnresolvedTransaction) {
  const direction = directionOf(transaction)
  const account = digitsOnly(transaction.counterparty_account)
  if (account) return `account:${account}:${direction}`

  const name = normalizeIdentity(transaction.counterparty_name)
  if (!name) return null

  return `name:${name}:${normalizeIdentity(transaction.counterparty_bank)}:${direction}`
}

function hydrateTransaction(
  transaction: UnresolvedTransaction,
  transactions: Transaction[]
): HydratedUnresolvedTransaction {
  const fullMatch = transaction.transaction_id
    ? transactions.find((item) => item.transaction_id === transaction.transaction_id)
    : undefined

  if (fullMatch) {
    return {
      ...transaction,
      transaction_id: fullMatch.transaction_id,
      direction: fullMatch.direction,
      transaction_type: fullMatch.transaction_type,
      counterparty_name: fullMatch.counterparty_name,
      counterparty_bank: fullMatch.counterparty_bank,
      counterparty_account: fullMatch.counterparty_account ?? null,
      accounting_category: fullMatch.accounting_category,
      requires_user_review: fullMatch.requires_user_review,
    }
  }

  if (transaction.transaction_id) return transaction

  const sourceIndexMatch = transaction.source_index != null
    ? transactions.find((item) => item.source_index === transaction.source_index)
    : undefined
  const fallbackMatch = sourceIndexMatch ?? transactions.find((item) => (
    item.trans_date === transaction.date
    && item.description_raw.slice(0, 100) === transaction.description
    && Number(item.credit || 0) === Number(transaction.credit || 0)
    && Number(item.debit || 0) === Number(transaction.debit || 0)
  ))

  if (!fallbackMatch) return transaction

  return {
    ...transaction,
    transaction_id: fallbackMatch.transaction_id,
    direction: fallbackMatch.direction,
    transaction_type: fallbackMatch.transaction_type,
    counterparty_name: fallbackMatch.counterparty_name,
    counterparty_bank: fallbackMatch.counterparty_bank,
    counterparty_account: fallbackMatch.counterparty_account ?? null,
    accounting_category: fallbackMatch.accounting_category,
    requires_user_review: fallbackMatch.requires_user_review,
  }
}

export function UnresolvedList({
  jobId,
  unresolved,
  transactions = [],
}: {
  jobId: string
  unresolved: Unresolved
  transactions?: Transaction[]
}) {
  const router = useRouter()
  const [isPending, startTransition] = useTransition()
  const [selected, setSelected] = useState<UnresolvedTransaction | null>(null)
  const [classified, setClassified] = useState<Set<string>>(() => new Set())

  const resolvedTransactions = unresolved.transactions
    .map((transaction) => hydrateTransaction(transaction, transactions))
    .filter((transaction) => transaction.requires_user_review !== false)

  if (resolvedTransactions.length <= 0) return null
  const reviewCount = resolvedTransactions.length
  const reviewAmount = resolvedTransactions.reduce(
    (total, transaction) => total + Number(transaction.credit || 0) + Number(transaction.debit || 0),
    0
  )
  const reviewWarning = (
    `${formatNaira(reviewAmount)} in transactions could not be confirmed for operating classification. `
    + 'Review these before using this report for financial decisions.'
  )
  const selectedKey = selected ? similarityKey(selected) : null
  const similarTransactions = selectedKey
    ? resolvedTransactions.filter((transaction, index) => (
        !classified.has(transactionKey(transaction, index))
        && similarityKey(transaction) === selectedKey
      ))
    : []
  const similarTransactionIds = similarTransactions
    .map((transaction) => transaction.transaction_id)
    .filter((transactionId): transactionId is string => Boolean(transactionId))
  const similarCount = selected ? similarTransactions.length : 1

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
    window.setTimeout(refreshReport, 8000)
  }

  return (
    <section className="overflow-hidden rounded-lg border border-orange-200/80 bg-card">
      <div className="border-b border-orange-200/80 bg-orange-50/80 px-4 py-3">
        <h2 className="text-base font-semibold text-slate-950">Unresolved transactions</h2>
      </div>
      <div className="space-y-4 p-4">
        <div className="flex items-start gap-3 rounded-lg bg-orange-50/80 p-4 text-orange-800">
          <TriangleAlert className="mt-0.5 h-5 w-5" />
          <div>
            <p className="font-medium">{reviewCount.toLocaleString()} transactions need review</p>
            <p className="mt-1 text-sm">
              {reviewWarning}
            </p>
          </div>
        </div>

        <div className="overflow-hidden rounded-lg border border-slate-300/70 bg-card">
          <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Date</TableHead>
              <TableHead>Description</TableHead>
              <TableHead>Counterparty</TableHead>
              <TableHead className="text-right">Credit</TableHead>
              <TableHead className="text-right">Debit</TableHead>
              <TableHead>Note</TableHead>
              <TableHead className="text-right">Action</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {resolvedTransactions.map((transaction, index) => {
              const key = transactionKey(transaction, index)
              const isClassified = classified.has(key) || (transaction.transaction_id ? classified.has(transaction.transaction_id) : false)
              return (
                <TableRow key={key}>
                  <TableCell className="text-slate-600">{transaction.date}</TableCell>
                  <TableCell className="min-w-0 max-w-72 whitespace-normal break-words font-medium text-slate-900 [overflow-wrap:anywhere]">
                    {transaction.description}
                  </TableCell>
                  <TableCell className="min-w-0 max-w-44 whitespace-normal break-words text-slate-600 [overflow-wrap:anywhere]">
                    {transaction.counterparty_name || transaction.counterparty_account || '-'}
                  </TableCell>
                  <TableCell className="text-right text-green-700">
                    {transaction.credit ? formatNaira(transaction.credit) : '-'}
                  </TableCell>
                  <TableCell className="text-right text-red-700">
                    {transaction.debit ? formatNaira(transaction.debit) : '-'}
                  </TableCell>
                  <TableCell className="min-w-0 max-w-56 whitespace-normal break-words text-slate-600 [overflow-wrap:anywhere]">{transaction.note}</TableCell>
                  <TableCell className="text-right">
                    {isClassified ? (
                      <span className="inline-flex items-center gap-1 text-sm font-medium text-green-700">
                        <CheckCircle2 className="h-4 w-4" />
                        Classified
                      </span>
                    ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={isPending || !transaction.transaction_id}
                        onClick={() => setSelected(transaction)}
                      >
                        Classify
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
          </Table>
        </div>

        {selected && (
          <ClassifyModal
            key={selected.transaction_id || selected.source_index || selected.description}
            jobId={jobId}
            transaction={selected}
            similarCount={similarCount}
            similarTransactionIds={similarTransactionIds}
            open={selected !== null}
            onOpenChange={(open) => {
              if (!open) setSelected(null)
            }}
            onSuccess={markClassified}
          />
        )}
      </div>
    </section>
  )
}
