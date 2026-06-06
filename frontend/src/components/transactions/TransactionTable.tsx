'use client'

import { useMemo, useState } from 'react'
import { TransactionFilters, type TransactionSourceFilter } from '@/components/transactions/TransactionFilters'
import { referenceMonthLabel, TransactionRow } from '@/components/transactions/TransactionRow'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import type { Transaction } from '@/lib/types/statement'
import { cn } from '@/lib/utils'

interface TransactionTableProps {
  transactions: Transaction[]
  initialSourceFilter?: TransactionSourceFilter
  onClassifyTransaction?: (transaction: Transaction) => void
  className?: string
}

function isUserClassified(transaction: Transaction) {
  return Boolean(
    transaction.user_classified ||
    transaction.review_status === 'reviewed' ||
    transaction.classification_source === 'user_review'
  )
}

function isPreClassified(transaction: Transaction) {
  return transaction.pre_classified_from_reference === true
}

function matchesSourceFilter(transaction: Transaction, source: TransactionSourceFilter) {
  if (source === 'all') return true
  if (source === 'pre_classified_from_reference') return isPreClassified(transaction)
  if (source === 'user_classified') return isUserClassified(transaction)
  if (source === 'needs_review') return transaction.requires_user_review === true

  return (
    transaction.requires_user_review !== true &&
    !isUserClassified(transaction) &&
    !isPreClassified(transaction)
  )
}

function referencePeriodText(transaction: Transaction | undefined) {
  if (!transaction) return 'previous'
  return transaction.reference_period || referenceMonthLabel(transaction)
}

export function TransactionTable({
  transactions,
  initialSourceFilter = 'all',
  onClassifyTransaction,
  className,
}: TransactionTableProps) {
  const [sourceFilter, setSourceFilter] = useState<TransactionSourceFilter>(initialSourceFilter)
  const filteredTransactions = useMemo(
    () => transactions.filter((transaction) => matchesSourceFilter(transaction, sourceFilter)),
    [sourceFilter, transactions]
  )
  const firstPreClassified = filteredTransactions.find(isPreClassified) || transactions.find(isPreClassified)

  return (
    <div className={cn('space-y-4', className)}>
      <TransactionFilters source={sourceFilter} onSourceChange={setSourceFilter} />

      {sourceFilter === 'pre_classified_from_reference' && (
        <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
          These transactions were pre-classified from your {referencePeriodText(firstPreClassified)} statement.
          <br />
          Review each one and correct any that are wrong.
        </div>
      )}

      <div className="rounded-lg border border-slate-200 bg-white">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Date</TableHead>
              <TableHead>Description</TableHead>
              <TableHead>Counterparty</TableHead>
              <TableHead>Direction</TableHead>
              <TableHead className="text-right">Amount</TableHead>
              <TableHead>Category</TableHead>
              <TableHead className="text-right">Action</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {filteredTransactions.length > 0 ? (
              filteredTransactions.map((transaction) => (
                <TransactionRow
                  key={transaction.transaction_id}
                  transaction={transaction}
                  onClassify={onClassifyTransaction}
                />
              ))
            ) : (
              <TableRow>
                <TableCell colSpan={7} className="px-4 py-10 text-center text-sm text-slate-600">
                  No transactions match this source filter.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  )
}

export { matchesSourceFilter }
