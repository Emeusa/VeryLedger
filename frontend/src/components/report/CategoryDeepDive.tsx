'use client'

import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import {
  ArrowDownCircle,
  ArrowUpCircle,
  Calculator,
  Download,
  Percent,
  ReceiptText,
  Users,
} from 'lucide-react'
import type { CashFlowStatement } from '@/lib/types/report'
import type { Transaction } from '@/lib/types/statement'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { statementsApi } from '@/lib/api/statements'
import { cn } from '@/lib/utils/classNames'
import { formatNaira } from '@/lib/utils/currency'

type CategorySide = 'income' | 'expense' | 'gambling_return' | 'gambling_stake'

interface CategoryOption {
  id: string
  label: string
  side: CategorySide
  total: number
  count: number
}

interface MonthlyRow {
  month: string
  total: number
  count: number
}

interface CounterpartyRow {
  name: string
  total: number
  count: number
}

interface CategoryDeepDiveProps {
  cashFlow: CashFlowStatement
  jobId: string
  transactions: Transaction[]
  reportLabel: string
}

const TABLE_LIMIT = 25

function normalizeCategory(value: string | null | undefined) {
  return String(value ?? '')
    .trim()
    .toLowerCase()
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
}

function buildCategoryOptions(cashFlow: CashFlowStatement) {
  const expenseOptions = Object.entries(cashFlow.operating.expense_breakdown ?? {})
    .map(([label, data]) => ({
      id: `expense:${label}`,
      label,
      side: 'expense' as const,
      total: data.total,
      count: data.count,
    }))
    .sort((a, b) => b.total - a.total)

  const incomeOptions = Object.entries(cashFlow.operating.income_breakdown ?? {})
    .map(([label, data]) => ({
      id: `income:${label}`,
      label,
      side: 'income' as const,
      total: data.total,
      count: data.count,
    }))
    .sort((a, b) => b.total - a.total)

  const gamblingOptions: CategoryOption[] = []
  if ((cashFlow.gambling.return_count ?? 0) > 0 || (cashFlow.gambling.total_returned ?? 0) > 0) {
    gamblingOptions.push({
      id: 'gambling_return:Gambling Returns',
      label: 'Gambling Returns',
      side: 'gambling_return',
      total: cashFlow.gambling.total_returned,
      count: cashFlow.gambling.return_count,
    })
  }
  if ((cashFlow.gambling.stake_count ?? 0) > 0 || (cashFlow.gambling.total_staked ?? 0) > 0) {
    gamblingOptions.push({
      id: 'gambling_stake:Gambling Stakes',
      label: 'Gambling Stakes',
      side: 'gambling_stake',
      total: cashFlow.gambling.total_staked,
      count: cashFlow.gambling.stake_count,
    })
  }

  return {
    expenseOptions,
    incomeOptions,
    gamblingOptions,
    allOptions: [...expenseOptions, ...incomeOptions, ...gamblingOptions],
  }
}

function amountFor(transaction: Transaction, side: CategorySide) {
  return side === 'income' || side === 'gambling_return'
    ? Number(transaction.credit || 0)
    : Number(transaction.debit || 0)
}

function matchesCategory(transaction: Transaction, category: CategoryOption) {
  if (category.side === 'gambling_return') {
    return transaction.accounting_category === 'income_gambling_return'
  }
  if (category.side === 'gambling_stake') {
    return transaction.accounting_category === 'expense_gambling_stake'
  }

  if (transaction.in_pnl !== true || transaction.pnl_side !== category.side) {
    return false
  }

  const target = normalizeCategory(category.label)
  const subgroup = normalizeCategory(transaction.category_subgroup)
  const display = normalizeCategory(transaction.category_display)
  const accounting = normalizeCategory(transaction.accounting_category)

  return subgroup === target || display === target || accounting.endsWith(target)
}

function monthKey(date: string | null | undefined) {
  const value = String(date ?? '')
  return /^\d{4}-\d{2}/.test(value) ? value.slice(0, 7) : 'Undated'
}

function dateScore(date: string | null | undefined) {
  const parsed = Date.parse(String(date ?? ''))
  return Number.isFinite(parsed) ? parsed : 0
}

function formatPercent(value: number) {
  if (!Number.isFinite(value)) return '0%'
  if (value === 0) return '0%'
  return `${value < 10 ? value.toFixed(1) : value.toFixed(0)}%`
}

function roundMoney(value: number) {
  return Math.round(value * 100) / 100
}

function slugify(value: string) {
  return (
    value
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 80) || 'report'
  )
}

function csvCell(value: unknown) {
  const text = value === null || value === undefined ? '' : String(value)
  return `"${text.replace(/"/g, '""')}"`
}

function csvRow(values: unknown[]) {
  return values.map(csvCell).join(',')
}

function triggerTextDownload(content: string, filename: string, type: string) {
  const blob = new Blob([content], { type })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  link.href = url
  link.download = filename
  link.rel = 'noopener noreferrer'
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')

  link.href = url
  link.download = filename
  link.rel = 'noopener noreferrer'
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

function transactionExportRow(transaction: Transaction, side: CategorySide) {
  return {
    transaction_id: transaction.transaction_id,
    date: transaction.trans_date,
    value_date: transaction.value_date,
    description: transaction.description_raw,
    counterparty: transaction.counterparty_name || 'Unspecified',
    category: transaction.category_subgroup || transaction.category_display || transaction.accounting_category,
    debit: transaction.debit,
    credit: transaction.credit,
    amount: roundMoney(amountFor(transaction, side)),
    direction: transaction.direction,
    channel: transaction.channel,
    reference: transaction.reference,
    confidence: transaction.confidence,
    requires_review: transaction.requires_user_review,
    classification_note: transaction.classification_note,
  }
}

function monthlyRows(transactions: Transaction[], side: CategorySide): MonthlyRow[] {
  const byMonth = new Map<string, MonthlyRow>()

  for (const transaction of transactions) {
    const month = monthKey(transaction.trans_date)
    const current = byMonth.get(month) ?? { month, total: 0, count: 0 }
    current.total += amountFor(transaction, side)
    current.count += 1
    byMonth.set(month, current)
  }

  return Array.from(byMonth.values())
    .map((row) => ({ ...row, total: Math.round(row.total * 100) / 100 }))
    .sort((a, b) => a.month.localeCompare(b.month))
}

function counterpartyRows(transactions: Transaction[], side: CategorySide): CounterpartyRow[] {
  const byName = new Map<string, CounterpartyRow>()

  for (const transaction of transactions) {
    const name = transaction.counterparty_name?.trim() || 'Unspecified'
    const current = byName.get(name) ?? { name, total: 0, count: 0 }
    current.total += amountFor(transaction, side)
    current.count += 1
    byName.set(name, current)
  }

  return Array.from(byName.values())
    .map((row) => ({ ...row, total: Math.round(row.total * 100) / 100 }))
    .sort((a, b) => b.total - a.total || b.count - a.count)
    .slice(0, 5)
}

export function CategoryDeepDive({ cashFlow, jobId, transactions, reportLabel }: CategoryDeepDiveProps) {
  const [pdfLoading, setPdfLoading] = useState(false)
  const { expenseOptions, incomeOptions, gamblingOptions, allOptions } = useMemo(
    () => buildCategoryOptions(cashFlow),
    [cashFlow]
  )
  const defaultCategoryId = expenseOptions[0]?.id ?? incomeOptions[0]?.id ?? gamblingOptions[0]?.id ?? ''
  const [selectedId, setSelectedId] = useState(defaultCategoryId)

  const selected = allOptions.find((category) => category.id === selectedId) ?? allOptions[0]

  const selectedTransactions = useMemo(() => {
    if (!selected) return []

    return transactions
      .filter((transaction) => matchesCategory(transaction, selected))
      .sort((a, b) => dateScore(b.trans_date) - dateScore(a.trans_date))
  }, [selected, transactions])

  if (!selected) {
    return (
      <section className="overflow-hidden rounded-lg border border-slate-300/70 bg-card">
        <div className="border-b border-slate-300/70 bg-slate-100/60 px-4 py-3">
          <h2 className="text-base font-semibold text-slate-950">Category deep dive</h2>
        </div>
        <div className="p-4">
          <div className="rounded-lg border border-dashed border-slate-300/70 bg-slate-50/60 p-6 text-sm text-slate-600">
            No income, expense, or gambling categories were found in this report.
          </div>
        </div>
      </section>
    )
  }

  const isExpense = selected.side === 'expense' || selected.side === 'gambling_stake'
  const isGambling = selected.side === 'gambling_return' || selected.side === 'gambling_stake'
  const sideTotal = selected.side === 'gambling_return'
    ? cashFlow.gambling.total_returned
    : selected.side === 'gambling_stake'
      ? cashFlow.gambling.total_staked
      : isExpense
        ? cashFlow.operating.total_expenses
        : cashFlow.operating.total_income
  const share = sideTotal > 0 ? (selected.total / sideTotal) * 100 : 0
  const average = selected.count > 0 ? selected.total / selected.count : 0
  const trendRows = monthlyRows(selectedTransactions, selected.side)
  const maxMonthTotal = Math.max(...trendRows.map((row) => row.total), 1)
  const topCounterparties = counterpartyRows(selectedTransactions, selected.side)
  const visibleTransactions = selectedTransactions.slice(0, TABLE_LIMIT)
  const exportBaseFilename = `${slugify(reportLabel)}_${slugify(selected.label)}_category-deep-dive`

  const buildExportData = () => ({
    report: {
      label: reportLabel,
      account_platform: cashFlow.account.platform,
      account_number: cashFlow.account.number,
      period: cashFlow.period,
      generated_at: new Date().toISOString(),
    },
    category: {
      name: selected.label,
      side: selected.side,
    },
    summary: {
      total: roundMoney(selected.total),
      count: selected.count,
      average: roundMoney(average),
      share_percent: roundMoney(share),
      share_label: formatPercent(share),
      side_total: roundMoney(sideTotal),
      matching_transaction_count: selectedTransactions.length,
    },
    monthly_trend: trendRows,
    top_counterparties: topCounterparties,
    transactions: selectedTransactions.map((transaction) => transactionExportRow(transaction, selected.side)),
  })

  const handleCsvDownload = () => {
    const data = buildExportData()
    const rows: string[] = [
      csvRow(['Summary']),
      csvRow(['Report', data.report.label]),
      csvRow(['Account platform', data.report.account_platform]),
      csvRow(['Account number', data.report.account_number]),
      csvRow(['Period', data.report.period.label]),
      csvRow(['Generated at', data.report.generated_at]),
      csvRow(['Category', data.category.name]),
      csvRow(['Side', data.category.side]),
      csvRow(['Total', data.summary.total]),
      csvRow(['Transactions', data.summary.count]),
      csvRow(['Matching transactions', data.summary.matching_transaction_count]),
      csvRow(['Average', data.summary.average]),
      csvRow(['Share', data.summary.share_label]),
      '',
      csvRow(['Monthly trend']),
      csvRow(['Month', 'Transactions', 'Total']),
      ...data.monthly_trend.map((row) => csvRow([row.month, row.count, row.total])),
      '',
      csvRow(['Top counterparties']),
      csvRow(['Counterparty', 'Transactions', 'Total']),
      ...data.top_counterparties.map((row) => csvRow([row.name, row.count, row.total])),
      '',
      csvRow(['Transactions']),
      csvRow([
        'Transaction ID',
        'Date',
        'Value Date',
        'Description',
        'Counterparty',
        'Category',
        'Debit',
        'Credit',
        'Amount',
        'Direction',
        'Channel',
        'Reference',
        'Confidence',
        'Requires Review',
        'Classification Note',
      ]),
      ...data.transactions.map((transaction) =>
        csvRow([
          transaction.transaction_id,
          transaction.date,
          transaction.value_date,
          transaction.description,
          transaction.counterparty,
          transaction.category,
          transaction.debit,
          transaction.credit,
          transaction.amount,
          transaction.direction,
          transaction.channel,
          transaction.reference,
          transaction.confidence,
          transaction.requires_review,
          transaction.classification_note,
        ])
      ),
    ]

    triggerTextDownload(rows.join('\r\n'), `${exportBaseFilename}.csv`, 'text/csv;charset=utf-8')
  }

  const handlePdfDownload = async () => {
    setPdfLoading(true)
    try {
      const { blob, filename } = await statementsApi.downloadCategoryReportPdf(
        jobId,
        selected.side,
        selected.label
      )
      triggerBlobDownload(blob, filename)
    } catch {
      toast.error('Could not download category PDF')
    } finally {
      setPdfLoading(false)
    }
  }

  const tone = isExpense
    ? {
        icon: ArrowDownCircle,
        text: 'text-red-700',
        bg: 'bg-red-50',
        bar: 'bg-red-500',
        softBar: 'bg-red-100',
        label: isGambling ? 'Gambling category' : 'Expense category',
        totalLabel: isGambling ? 'Gambling stake value' : 'Category spend',
        poolLabel: isGambling ? 'of total gambling stakes' : 'of total expenses',
      }
    : {
        icon: ArrowUpCircle,
        text: 'text-green-700',
        bg: 'bg-green-50',
        bar: 'bg-green-500',
        softBar: 'bg-green-100',
        label: isGambling ? 'Gambling category' : 'Income category',
        totalLabel: isGambling ? 'Gambling return value' : 'Category income',
        poolLabel: isGambling ? 'of total gambling returns' : 'of total income',
      }

  const SideIcon = tone.icon

  return (
    <section className="overflow-hidden rounded-lg border border-slate-300/70 bg-card">
      <div className="flex flex-col gap-4 border-b border-slate-300/70 bg-slate-100/60 px-4 py-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-950">Category deep dive</h2>
          <p className="mt-1 text-sm text-slate-500">
            Operating income, expense, and gambling detail from the parsed transactions.
          </p>
        </div>
        <div className="flex flex-col gap-3 sm:items-end">
          <label className="flex flex-col gap-1 text-sm font-medium text-slate-700">
            Category
            <select
              className="h-9 min-w-64 rounded-lg border border-slate-300 bg-card px-3 text-sm font-medium text-slate-900 outline-none transition-colors focus:border-blue-500 focus:ring-3 focus:ring-blue-100"
              value={selected.id}
              onChange={(event) => setSelectedId(event.target.value)}
            >
              {expenseOptions.length > 0 && (
                <optgroup label="Expenses">
                  {expenseOptions.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.label}
                    </option>
                  ))}
                </optgroup>
              )}
              {incomeOptions.length > 0 && (
                <optgroup label="Income">
                  {incomeOptions.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.label}
                    </option>
                  ))}
                </optgroup>
              )}
              {gamblingOptions.length > 0 && (
                <optgroup label="Gambling">
                  {gamblingOptions.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.label}
                    </option>
                  ))}
                </optgroup>
              )}
            </select>
          </label>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" onClick={handleCsvDownload}>
              <Download className="mr-2 h-4 w-4" />
              Download CSV
            </Button>
            <Button size="sm" variant="outline" disabled={pdfLoading} onClick={handlePdfDownload}>
              <Download className="mr-2 h-4 w-4" />
              {pdfLoading ? 'Preparing PDF...' : 'Download PDF'}
            </Button>
          </div>
        </div>
      </div>
      <div className="space-y-5 p-4">
        <div className="flex flex-col gap-4 rounded-lg border border-slate-300/70 bg-slate-50/60 p-4 md:flex-row md:items-center md:justify-between">
          <div className="flex items-center gap-3">
            <div className={cn('flex h-11 w-11 items-center justify-center rounded-lg', tone.bg, tone.text)}>
              <SideIcon className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs font-semibold uppercase text-slate-500">{tone.label}</p>
              <h2 className="mt-1 text-xl font-semibold text-slate-950">{selected.label}</h2>
            </div>
          </div>
          <div className="text-left md:text-right">
            <p className="text-sm text-slate-500">{tone.totalLabel}</p>
            <p className={cn('mt-1 text-2xl font-bold', tone.text)}>{formatNaira(selected.total)}</p>
          </div>
        </div>

        <div className="grid gap-3 md:grid-cols-4">
          <div className="rounded-lg bg-slate-100/70 p-4">
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <ReceiptText className="h-4 w-4" />
              Total
            </div>
            <p className="mt-2 text-lg font-semibold text-slate-950">{formatNaira(selected.total)}</p>
          </div>
          <div className="rounded-lg bg-slate-100/70 p-4">
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <Calculator className="h-4 w-4" />
              Average
            </div>
            <p className="mt-2 text-lg font-semibold text-slate-950">{formatNaira(average)}</p>
          </div>
          <div className="rounded-lg bg-slate-100/70 p-4">
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <Users className="h-4 w-4" />
              Transactions
            </div>
            <p className="mt-2 text-lg font-semibold text-slate-950">{selected.count.toLocaleString()}</p>
          </div>
          <div className="rounded-lg bg-slate-100/70 p-4">
            <div className="flex items-center gap-2 text-sm text-slate-500">
              <Percent className="h-4 w-4" />
              Report share
            </div>
            <p className="mt-2 text-lg font-semibold text-slate-950">{formatPercent(share)}</p>
            <p className="mt-1 text-xs text-slate-500">{tone.poolLabel}</p>
          </div>
        </div>

        <div className="grid gap-6 xl:grid-cols-[minmax(0,1.2fr)_minmax(280px,0.8fr)]">
          <div className="rounded-lg border border-slate-300/70 bg-slate-50/50 p-4">
            <div className="mb-4 flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold text-slate-950">Monthly trend</h3>
              <span className="text-xs text-slate-500">{trendRows.length.toLocaleString()} months</span>
            </div>
            <div className="space-y-3">
              {trendRows.length > 0 ? (
                trendRows.map((row) => (
                  <div key={row.month} className="grid grid-cols-[4.5rem_minmax(0,1fr)_6.5rem] items-center gap-3 text-sm">
                    <span className="font-medium text-slate-600">{row.month}</span>
                    <div className={cn('h-2 overflow-hidden rounded-full', tone.softBar)}>
                      <div
                        className={cn('h-full rounded-full', tone.bar)}
                        style={{ width: `${Math.max((row.total / maxMonthTotal) * 100, 5)}%` }}
                      />
                    </div>
                    <span className={cn('text-right font-semibold', tone.text)}>{formatNaira(row.total)}</span>
                  </div>
                ))
              ) : (
                <p className="rounded-lg bg-slate-100/70 p-4 text-sm text-slate-600">
                  No dated transactions were found for this category.
                </p>
              )}
            </div>
          </div>

          <div className="rounded-lg border border-slate-300/70 bg-slate-50/50 p-4">
            <div className="mb-4 flex items-center justify-between gap-3">
              <h3 className="text-sm font-semibold text-slate-950">Top counterparties</h3>
              <span className="text-xs text-slate-500">By value</span>
            </div>
            <div className="space-y-3">
              {topCounterparties.map((counterparty) => (
                <div key={counterparty.name} className="flex items-start justify-between gap-3 border-b border-slate-100 pb-3 last:border-0 last:pb-0">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-900">{counterparty.name}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      {counterparty.count.toLocaleString()} transaction{counterparty.count === 1 ? '' : 's'}
                    </p>
                  </div>
                  <p className={cn('shrink-0 text-sm font-semibold', tone.text)}>{formatNaira(counterparty.total)}</p>
                </div>
              ))}
              {topCounterparties.length === 0 && (
                <p className="rounded-lg bg-slate-100/70 p-4 text-sm text-slate-600">
                  No counterparties were found for this category.
                </p>
              )}
            </div>
          </div>
        </div>

        <div className="overflow-hidden rounded-lg border border-slate-300/70 bg-card">
          <div className="flex flex-col gap-1 border-b border-slate-300/70 bg-slate-100/60 p-4 sm:flex-row sm:items-center sm:justify-between">
            <h3 className="text-sm font-semibold text-slate-950">Transactions</h3>
            <p className="text-xs text-slate-500">
              Showing {visibleTransactions.length.toLocaleString()} of {selectedTransactions.length.toLocaleString()}
            </p>
          </div>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Date</TableHead>
                <TableHead>Description</TableHead>
                <TableHead>Counterparty</TableHead>
                <TableHead className="text-right">Amount</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {visibleTransactions.map((transaction) => {
                const amount = amountFor(transaction, selected.side)
                return (
                  <TableRow key={transaction.transaction_id}>
                    <TableCell className="text-slate-600">{transaction.trans_date || '-'}</TableCell>
                    <TableCell className="min-w-0 max-w-96 whitespace-normal break-words font-medium text-slate-900 [overflow-wrap:anywhere]">
                      {transaction.description_raw || '-'}
                    </TableCell>
                    <TableCell className="min-w-0 max-w-56 whitespace-normal break-words text-slate-600 [overflow-wrap:anywhere]">
                      {transaction.counterparty_name || 'Unspecified'}
                    </TableCell>
                    <TableCell className={cn('text-right font-semibold', tone.text)}>
                      {amount > 0 ? formatNaira(amount) : '-'}
                    </TableCell>
                  </TableRow>
                )
              })}
              {visibleTransactions.length === 0 && (
                <TableRow>
                  <TableCell colSpan={4} className="py-8 text-center text-sm text-slate-600">
                    No matching transactions were found for this category.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      </div>
    </section>
  )
}
