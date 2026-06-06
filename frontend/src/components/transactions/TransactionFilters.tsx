'use client'

export type TransactionSourceFilter =
  | 'all'
  | 'pre_classified_from_reference'
  | 'user_classified'
  | 'auto_classified'
  | 'needs_review'

export const TRANSACTION_SOURCE_FILTERS: Array<{
  value: TransactionSourceFilter
  label: string
}> = [
  { value: 'all', label: 'All' },
  { value: 'pre_classified_from_reference', label: 'Pre-classified from reference' },
  { value: 'user_classified', label: 'Classified by you' },
  { value: 'auto_classified', label: 'Auto-classified' },
  { value: 'needs_review', label: 'Needs review' },
]

interface TransactionFiltersProps {
  source: TransactionSourceFilter
  onSourceChange: (source: TransactionSourceFilter) => void
  disabled?: boolean
}

export function TransactionFilters({
  source,
  onSourceChange,
  disabled = false,
}: TransactionFiltersProps) {
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
      <label className="flex flex-col gap-1 text-sm font-medium text-slate-700 sm:flex-row sm:items-center">
        Source
        <select
          value={source}
          disabled={disabled}
          onChange={(event) => onSourceChange(event.target.value as TransactionSourceFilter)}
          className="h-9 min-w-64 rounded-lg border border-slate-200 bg-white px-3 text-sm font-normal text-slate-900 outline-none transition focus:border-blue-500 focus:ring-2 focus:ring-blue-100 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {TRANSACTION_SOURCE_FILTERS.map((filter) => (
            <option key={filter.value} value={filter.value}>
              {filter.label}
            </option>
          ))}
        </select>
      </label>
    </div>
  )
}
