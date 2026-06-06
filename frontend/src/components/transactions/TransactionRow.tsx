'use client'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { TableCell, TableRow } from '@/components/ui/table'
import type { Transaction } from '@/lib/types/statement'

interface TransactionRowProps {
  transaction: Transaction
  onClassify?: (transaction: Transaction) => void
}

function formatDate(value: string | null | undefined) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  return new Intl.DateTimeFormat('en-NG', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(date)
}

function formatAmount(transaction: Transaction) {
  const amount = transaction.direction === 'credit'
    ? Number(transaction.credit || 0)
    : Number(transaction.debit || 0)

  return new Intl.NumberFormat('en-NG', {
    style: 'currency',
    currency: 'NGN',
  }).format(amount)
}

function firstIsoDate(value: string | null | undefined) {
  if (!value) return null
  return value.match(/\d{4}-\d{2}-\d{2}/)?.[0] ?? null
}

export function referenceMonthLabel(transaction: Transaction) {
  const dateValue =
    firstIsoDate(transaction.reference_period) ||
    firstIsoDate(transaction.classification_note) ||
    transaction.reference_job_id

  if (!dateValue) return 'reference'

  const date = new Date(dateValue)
  if (Number.isNaN(date.getTime())) return 'reference'

  return new Intl.DateTimeFormat('en-NG', {
    month: 'short',
    year: 'numeric',
  }).format(date)
}

export function TransactionRow({ transaction, onClassify }: TransactionRowProps) {
  const isCredit = transaction.direction === 'credit'
  const category = transaction.category_display || transaction.accounting_category || 'Unclassified'
  const counterparty = transaction.counterparty_name || transaction.counterparty_account || '-'

  return (
    <TableRow>
      <TableCell className="text-slate-600">{formatDate(transaction.trans_date)}</TableCell>
      <TableCell className="max-w-96 whitespace-normal">
        <div className="font-medium text-slate-900">{transaction.description_raw || '-'}</div>
        {transaction.pre_classified_from_reference && (
          <Badge variant="outline" className="mt-2 border-slate-200 bg-slate-50 text-slate-600">
            from {referenceMonthLabel(transaction)}
          </Badge>
        )}
      </TableCell>
      <TableCell className="max-w-56 whitespace-normal text-slate-600">{counterparty}</TableCell>
      <TableCell>
        <Badge
          variant="outline"
          className={isCredit
            ? 'border-green-200 bg-green-50 text-green-700'
            : 'border-red-200 bg-red-50 text-red-700'}
        >
          {transaction.direction}
        </Badge>
      </TableCell>
      <TableCell className={isCredit ? 'text-right font-medium text-green-700' : 'text-right font-medium text-red-700'}>
        {formatAmount(transaction)}
      </TableCell>
      <TableCell className="max-w-56 whitespace-normal text-slate-700">{category}</TableCell>
      <TableCell className="text-right">
        <Button
          size="sm"
          variant="outline"
          disabled={!onClassify}
          onClick={() => onClassify?.(transaction)}
        >
          Classify
        </Button>
      </TableCell>
    </TableRow>
  )
}
