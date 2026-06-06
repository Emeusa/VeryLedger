'use client'

import type { QueueClientCount } from '@/lib/api/statements'
import { cn } from '@/lib/utils/classNames'

interface QueueClientFilterProps {
  clientCounts: QueueClientCount[]
  selected: string
  total: number
  onSelect: (id: string) => void
}

export function QueueClientFilter({
  clientCounts,
  selected,
  total,
  onSelect,
}: QueueClientFilterProps) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4">
      <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">
        Filter by Client
      </p>
      <div className="space-y-1">
        <button
          type="button"
          onClick={() => onSelect('all')}
          className={cn(
            'flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm transition-colors',
            selected === 'all'
              ? 'bg-brand-50 font-medium text-brand-700'
              : 'text-slate-600 hover:bg-slate-50'
          )}
        >
          <span>All clients</span>
          <span
            className={cn(
              'rounded-full px-2 py-0.5 text-xs font-medium',
              selected === 'all'
                ? 'bg-brand-100 text-brand-700'
                : 'bg-slate-100 text-slate-500'
            )}
          >
            {total.toLocaleString()}
          </span>
        </button>

        {clientCounts.map((client) => (
          <button
            key={client.client_account_id}
            type="button"
            onClick={() => onSelect(client.client_account_id)}
            className={cn(
              'flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm transition-colors',
              selected === client.client_account_id
                ? 'bg-brand-50 font-medium text-brand-700'
                : 'text-slate-600 hover:bg-slate-50'
            )}
          >
            <div className="flex min-w-0 items-center gap-2">
              <div
                className="h-2 w-2 flex-shrink-0 rounded-full"
                style={{ backgroundColor: client.client_account_colour }}
              />
              <span className="truncate">{client.client_account_name}</span>
            </div>
            <span
              className={cn(
                'ml-2 flex-shrink-0 rounded-full px-2 py-0.5 text-xs font-medium',
                selected === client.client_account_id
                  ? 'bg-brand-100 text-brand-700'
                  : 'bg-slate-100 text-slate-500'
              )}
            >
              {client.count.toLocaleString()}
            </span>
          </button>
        ))}
      </div>
    </div>
  )
}
