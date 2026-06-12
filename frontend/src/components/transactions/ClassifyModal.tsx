'use client'

import { useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { statementsApi } from '@/lib/api/statements'
import { subscriptionsApi } from '@/lib/api/subscriptions'
import { formatNaira } from '@/lib/utils/currency'
import type { CashFlowStatement } from '@/lib/types/report'
import type { CustomCategoryLabel } from '@/lib/types/statement'

type UnresolvedTransaction = CashFlowStatement['unresolved']['transactions'][number] & {
  category_display?: string | null
  category_subgroup?: string | null
  requires_user_review?: boolean | null
}
type ClassificationScope = 'single' | 'similar'
type Direction = 'credit' | 'debit'
type ModalMode = 'classify' | 'edit'

interface CategoryOption {
  value: string
  label: string
  group: string
  directions: Direction[]
}

const CATEGORY_OPTIONS: CategoryOption[] = [
  { value: 'income_business_revenue', label: 'Business Revenue', group: 'Income', directions: ['credit'] },
  { value: 'income_salary', label: 'Salary / Regular Income', group: 'Income', directions: ['credit'] },
  { value: 'income_interest', label: 'Interest Earned', group: 'Income', directions: ['credit'] },
  { value: 'income_transfer_in', label: 'Transfer Received', group: 'Income', directions: ['credit'] },
  { value: 'income_gambling_return', label: 'Gambling Returns', group: 'Income', directions: ['credit'] },
  { value: 'income_loan_received', label: 'Loan Received', group: 'Liabilities', directions: ['credit'] },
  { value: 'income_community_collection', label: 'Community Collection (Held)', group: 'Liabilities', directions: ['credit'] },
  { value: 'income_savings_withdrawal', label: 'Savings Withdrawal', group: 'Internal movements', directions: ['credit'] },
  { value: 'income_reversal', label: 'Transaction Reversal', group: 'Excluded', directions: ['credit'] },
  { value: 'financing_owner_contribution', label: 'Owner Contribution', group: 'Financing', directions: ['credit'] },
  { value: 'expense_telecoms_airtime', label: 'Airtime', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_telecoms_data', label: 'Mobile Data', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_utilities_electricity', label: 'Electricity', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_utilities_cable', label: 'Cable TV', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_bank_charges', label: 'Bank Charges', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_bank_fees', label: 'Bank Fees', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_tax_stamp_duty', label: 'Stamp Duty', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_tax_emtl', label: 'Electronic Money Transfer Levy', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_tax_vat', label: 'VAT on Bank Charges', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_tax_wht', label: 'Withholding Tax on Interest', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_card_fees', label: 'Card Fees', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_sms_fees', label: 'SMS Alert Fees', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_transfer_out', label: 'Transfer Sent', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_shopping', label: 'Shopping / E-commerce', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_fuel', label: 'Fuel', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_accommodation', label: 'Accommodation', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_gambling_stake', label: 'Gambling Stakes', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_direct_debit', label: 'Direct Debit / Subscription', group: 'Expenses', directions: ['debit'] },
  { value: 'expense_loan_repayment', label: 'Loan Repayment', group: 'Liabilities', directions: ['debit'] },
  { value: 'expense_savings_deposit', label: 'Savings Deposit', group: 'Internal movements', directions: ['debit'] },
  { value: 'excluded_self_transfer', label: 'Internal Transfer (Own Account)', group: 'Excluded', directions: ['credit', 'debit'] },
  { value: 'excluded_cash_withdrawal', label: 'POS Cash Withdrawal', group: 'Excluded', directions: ['debit'] },
  { value: 'financing_owner_drawing', label: 'Owner Drawing', group: 'Financing', directions: ['debit'] },
]

const CATEGORY_BY_VALUE = new Map(CATEGORY_OPTIONS.map((option) => [option.value, option]))

function normalizeLabel(label: string) {
  return label.toLowerCase().trim().replace(/\s+/g, ' ')
}

interface ClassifyModalProps {
  jobId: string
  transaction: UnresolvedTransaction
  similarCount: number
  similarTransactionIds: string[]
  mode?: ModalMode
  open: boolean
  onOpenChange: (open: boolean) => void
  onSuccess: (affectedTransactionIds: string[]) => void
}

export function ClassifyModal({
  jobId,
  transaction,
  similarCount,
  similarTransactionIds,
  mode = 'classify',
  open,
  onOpenChange,
  onSuccess,
}: ClassifyModalProps) {
  const direction = transaction.direction === 'credit' || transaction.direction === 'debit'
    ? transaction.direction
    : transaction.credit > 0
      ? 'credit'
      : 'debit'

  const categoryOptions = useMemo(
    () => CATEGORY_OPTIONS.filter((option) => option.directions.includes(direction)),
    [direction]
  )
  const initialCategory = (
    transaction.accounting_category
    && categoryOptions.some((option) => option.value === transaction.accounting_category)
  )
    ? transaction.accounting_category
    : categoryOptions[0]?.value ?? ''
  const initialPresetLabel = initialCategory ? CATEGORY_BY_VALUE.get(initialCategory)?.label : null
  const initialCurrentLabel = transaction.category_display || transaction.category_subgroup || ''
  const initialHasCustomLabel = Boolean(
    initialCurrentLabel
    && initialPresetLabel
    && normalizeLabel(initialCurrentLabel) !== normalizeLabel(initialPresetLabel)
  )

  const [accountingCategory, setAccountingCategory] = useState(initialCategory)
  const [useCustomLabel, setUseCustomLabel] = useState(initialHasCustomLabel)
  const [customCategoryLabel, setCustomCategoryLabel] = useState(
    initialHasCustomLabel ? initialCurrentLabel : ''
  )
  const [savedCustomLabels, setSavedCustomLabels] = useState<CustomCategoryLabel[]>([])
  const [savingScope, setSavingScope] = useState<ClassificationScope | null>(null)
  const { data: subscription } = useQuery({
    queryKey: ['subscription-me'],
    queryFn: subscriptionsApi.getMe,
    staleTime: 5 * 60 * 1000,
    enabled: open,
  })
  const canBulkClassify = subscription?.features.bulk_classification === true
  const showBulkAction = mode === 'classify' && transaction.requires_user_review === true && similarCount > 1

  useEffect(() => {
    if (!open || !accountingCategory) return

    let cancelled = false
    statementsApi
      .listCustomCategoryLabels(accountingCategory)
      .then((labels) => {
        if (!cancelled) setSavedCustomLabels(labels)
      })
      .catch(() => {
        if (!cancelled) setSavedCustomLabels([])
      })

    return () => {
      cancelled = true
    }
  }, [accountingCategory, open])

  const groupedOptions = useMemo(() => {
    const groups = new Map<string, CategoryOption[]>()
    for (const option of categoryOptions) {
      groups.set(option.group, [...(groups.get(option.group) ?? []), option])
    }
    return Array.from(groups.entries())
  }, [categoryOptions])

  const handleSubmit = async (scope: ClassificationScope) => {
    const cleanedCustomLabel = customCategoryLabel.trim()
    if (!transaction.transaction_id || !accountingCategory || (useCustomLabel && !cleanedCustomLabel)) return

    setSavingScope(scope)
    try {
      const result = await statementsApi.classifyReportTransactions(jobId, {
        transaction_id: transaction.transaction_id,
        accounting_category: accountingCategory,
        scope,
        ...(useCustomLabel ? { custom_category_label: cleanedCustomLabel } : {}),
      })
      const optimisticIds = scope === 'similar'
        ? similarTransactionIds
        : [transaction.transaction_id]
      const affectedIds = (
        result.affected_transaction_ids?.length
          ? result.affected_transaction_ids
          : optimisticIds
      ).filter(Boolean)
      if (useCustomLabel && cleanedCustomLabel) {
        setSavedCustomLabels((current) => {
          const normalized = normalizeLabel(cleanedCustomLabel)
          const existing = current.find((label) => normalizeLabel(label.label) === normalized)
          if (existing) {
            return current.map((label) => (
              label.id === existing.id
                ? { ...label, label: cleanedCustomLabel, use_count: label.use_count + 1 }
                : label
            ))
          }

          return [
            {
              id: `optimistic-${accountingCategory}-${normalized}`,
              accounting_category: accountingCategory,
              label: cleanedCustomLabel,
              use_count: 1,
            },
            ...current,
          ]
        })
      }

      onOpenChange(false)
      onSuccess(affectedIds)
      toast.success(result.operation_type === 'edit' ? 'Classification updated' : 'Classification saved')
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'Could not save classification')
    } finally {
      setSavingScope(null)
    }
  }

  const isSaving = savingScope !== null
  const customLabelMissing = useCustomLabel && !customCategoryLabel.trim()
  const amount = direction === 'credit' ? transaction.credit : transaction.debit
  const counterparty = transaction.counterparty_name || transaction.counterparty_account || 'Unspecified counterparty'

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="!flex !max-h-[calc(100dvh-2rem)] !w-[calc(100vw-1rem)] !max-w-[calc(100vw-1rem)] !flex-col !gap-0 !overflow-hidden !p-0 sm:!max-w-md">
        <DialogHeader className="shrink-0 border-b border-slate-200 px-4 pb-3 pt-4 pr-12">
          <DialogTitle>{mode === 'edit' ? 'Edit classification' : 'Classify transaction'}</DialogTitle>
          <DialogDescription className="text-xs leading-5 sm:text-sm">
            {mode === 'edit'
              ? 'Update this transaction without changing other matching rows.'
              : 'Choose a category, then decide whether to update only this transaction or all matching transactions.'}
          </DialogDescription>
        </DialogHeader>

        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-3">
          <div>
            <Label>Transaction</Label>
            <div className="mt-1 max-h-28 space-y-1 overflow-y-auto rounded-lg bg-slate-50 p-2.5 text-sm text-slate-700">
              <p className="break-words font-medium leading-5 text-slate-900 [overflow-wrap:anywhere]">{transaction.description}</p>
              <p className="break-words text-xs leading-5 [overflow-wrap:anywhere]">
                {counterparty} - {direction === 'credit' ? 'Received' : 'Transferred'} - {formatNaira(amount)}
              </p>
            </div>
          </div>

          <div>
            <Label htmlFor="accounting-category">Accounting category</Label>
            <select
              id="accounting-category"
              value={accountingCategory}
              onChange={(event) => setAccountingCategory(event.target.value)}
              className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-white px-2.5 text-sm outline-none focus:border-blue-500"
            >
              {groupedOptions.map(([group, options]) => (
                <optgroup key={group} label={group}>
                  {options.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>

          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
              <input
                type="checkbox"
                checked={useCustomLabel}
                onChange={(event) => setUseCustomLabel(event.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              Use custom label
            </label>
            <p className="text-xs leading-5 text-slate-500">
              Custom labels you use are saved to your account and will appear here next time.
            </p>
            {savedCustomLabels.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {savedCustomLabels.map((label) => (
                  <button
                    key={label.id}
                    type="button"
                    onClick={() => {
                      setUseCustomLabel(true)
                      setCustomCategoryLabel(label.label)
                    }}
                    className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-blue-300 hover:text-blue-700"
                  >
                    {label.label}
                  </button>
                ))}
              </div>
            )}
            {useCustomLabel && (
              <div>
                <Label htmlFor="custom-category-label">Custom label</Label>
                <Input
                  id="custom-category-label"
                  value={customCategoryLabel}
                  maxLength={80}
                  onChange={(event) => setCustomCategoryLabel(event.target.value)}
                  placeholder="Supplier Payments"
                />
              </div>
            )}
          </div>

          {showBulkAction && canBulkClassify && (
            <div className="rounded-lg border border-blue-100 bg-blue-50 p-2.5 text-sm leading-5 text-blue-900">
              Found {similarCount.toLocaleString()} same-direction transactions for this counterparty. Bulk
              classification will update only unresolved transactions in this report.
            </div>
          )}
          {showBulkAction && !canBulkClassify && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 text-sm leading-5 text-slate-600">
              Similar transactions were found, but bulk classification is available on Business and Practice plans.
            </div>
          )}
        </div>

        <div className="flex shrink-0 flex-col-reverse gap-2 border-t border-slate-200 bg-slate-50 px-4 py-3 sm:flex-row sm:justify-between">
          <Button variant="outline" disabled={isSaving} onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Button
              variant="outline"
              disabled={isSaving || !accountingCategory || !transaction.transaction_id || customLabelMissing}
              onClick={() => handleSubmit('single')}
            >
              {savingScope === 'single'
                ? 'Saving...'
                : mode === 'edit'
                  ? 'Save changes'
                  : 'This transaction only'}
            </Button>
            {showBulkAction && canBulkClassify && (
              <Button
                disabled={isSaving || !accountingCategory || !transaction.transaction_id || customLabelMissing}
                onClick={() => handleSubmit('similar')}
              >
                {savingScope === 'similar'
                  ? 'Saving...'
                  : `Apply to ${similarCount.toLocaleString()} similar`}
              </Button>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
