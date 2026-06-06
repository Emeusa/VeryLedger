'use client'

import { useState } from 'react'
import { AlertTriangle, ChevronDown, ChevronUp, Clock } from 'lucide-react'
import { Button } from '@/components/ui/button'
import type { QueueGroup, QueueItem } from '@/lib/api/statements'
import { formatNaira } from '@/lib/utils/currency'
import { cn } from '@/lib/utils/classNames'

interface QueueGroupCardProps {
  group: QueueGroup
  onClassify: (item: QueueItem) => void
}

function ageLabel(item: QueueItem) {
  if (item.age_status === 'critical') return `${item.days_old}d old`
  if (item.age_status === 'warning') return `${item.days_old}d old`
  return null
}

export function QueueGroupCard({ group, onClassify }: QueueGroupCardProps) {
  const [isCollapsed, setIsCollapsed] = useState(false)

  return (
    <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white">
      <button
        type="button"
        onClick={() => setIsCollapsed((current) => !current)}
        className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left transition-colors hover:bg-slate-50"
      >
        <div className="flex min-w-0 items-center gap-3">
          <div
            className="h-3 w-3 flex-shrink-0 rounded-full"
            style={{ backgroundColor: group.client_account_colour }}
          />
          <span className="truncate text-sm font-semibold text-slate-900">
            {group.client_account_name}
          </span>
          <span className="flex-shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
            {group.count.toLocaleString()} to review
          </span>
        </div>

        <div className="flex flex-shrink-0 items-center gap-3">
          <span className="text-xs text-slate-400">
            {formatNaira(group.total_amount)} total
          </span>
          {isCollapsed ? (
            <ChevronDown className="h-4 w-4 text-slate-400" />
          ) : (
            <ChevronUp className="h-4 w-4 text-slate-400" />
          )}
        </div>
      </button>

      {!isCollapsed && (
        <div className="divide-y divide-slate-50">
          {group.items.map((item) => (
            <QueueRow
              key={item.id || item.transaction_id}
              item={item}
              onClassify={() => onClassify(item)}
            />
          ))}
        </div>
      )}
    </section>
  )
}

function QueueRow({
  item,
  onClassify,
}: {
  item: QueueItem
  onClassify: () => void
}) {
  const visibleAge = ageLabel(item)
  const direction = item.direction === 'credit' ? 'credit' : 'debit'

  return (
    <div className="group flex items-center gap-4 px-5 py-3.5 transition-colors hover:bg-slate-50">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="max-w-sm truncate text-sm text-slate-800">
            {item.description_raw || 'No description'}
          </p>

          {item.is_large_amount && (
            <span className="inline-flex flex-shrink-0 items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-xs font-medium text-red-600">
              <AlertTriangle className="h-3 w-3" />
              Large
            </span>
          )}

          {visibleAge && (
            <span
              className={cn(
                'inline-flex flex-shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium',
                item.age_status === 'critical'
                  ? 'bg-red-50 text-red-600'
                  : 'bg-amber-50 text-amber-600'
              )}
            >
              <Clock className="h-3 w-3" />
              {visibleAge}
            </span>
          )}
        </div>

        <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-400">
          <span>{item.trans_date || 'No date'}</span>
          {item.counterparty_name && (
            <span className="truncate">{item.counterparty_name}</span>
          )}
          {item.classification_note && (
            <span className="max-w-xs truncate italic">{item.classification_note}</span>
          )
          }
        </div>
      </div>

      <div className="flex-shrink-0 text-right">
        <p
          className={cn(
            'text-sm font-semibold',
            direction === 'credit' ? 'text-green-600' : 'text-red-600'
          )}
        >
          {direction === 'credit' ? '+' : '-'}{formatNaira(item.amount)}
        </p>
        <p className="text-xs capitalize text-slate-400">{direction}</p>
      </div>

      <Button
        size="sm"
        variant="outline"
        disabled={!item.transaction_id}
        onClick={onClassify}
        className="flex-shrink-0 transition-opacity sm:opacity-0 sm:group-hover:opacity-100"
      >
        Classify
      </Button>
    </div>
  )
}
