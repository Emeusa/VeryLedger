'use client'

import { formatDistanceToNow } from 'date-fns'
import { Archive, Clock, Edit, FileText, FolderOpen, MoreHorizontal } from 'lucide-react'
import { useState } from 'react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ClientAccountModal } from '@/components/client-accounts/ClientAccountModal'
import type { ClientAccount } from '@/lib/api/statements'
import { cn } from '@/lib/utils/classNames'

const BUSINESS_TYPE_LABELS: Record<string, string> = {
  retail: 'Retail',
  service: 'Service',
  manufacturing: 'Manufacturing',
  hospitality: 'Hospitality',
  agriculture: 'Agriculture',
  technology: 'Technology',
  healthcare: 'Healthcare',
  education: 'Education',
  construction: 'Construction',
  logistics: 'Logistics',
  other: 'Other',
}

interface ClientAccountCardProps {
  account: ClientAccount
  onOpen: () => void
  onArchive: () => void
}

export function ClientAccountCard({ account, onOpen, onArchive }: ClientAccountCardProps) {
  const [showEdit, setShowEdit] = useState(false)

  return (
    <>
      <article
        className={cn(
          'rounded-lg border border-slate-200 bg-white p-4 transition-colors',
          'hover:border-slate-300 hover:bg-slate-50/40',
          account.is_archived && 'opacity-65'
        )}
      >
        <div className="flex items-start justify-between gap-3">
          <button
            type="button"
            onClick={onOpen}
            className="flex min-w-0 flex-1 cursor-pointer items-start gap-3 rounded-md text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2"
          >
            <span
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg"
              style={{ backgroundColor: `${account.colour}1A` }}
            >
              <FolderOpen className="h-5 w-5" style={{ color: account.colour }} />
            </span>
            <span className="min-w-0">
              <span className="block truncate text-sm font-semibold text-slate-900">
                {account.name}
              </span>
              {account.description ? (
                <span className="mt-1 line-clamp-2 block text-xs leading-5 text-slate-500">
                  {account.description}
                </span>
              ) : (
                <span className="mt-1 block text-xs text-slate-400">No description</span>
              )}
            </span>
          </button>

          <DropdownMenu>
            <DropdownMenuTrigger
              onClick={(event) => event.stopPropagation()}
              render={
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="text-slate-400 hover:text-slate-700"
                />
              }
            >
              <MoreHorizontal className="h-4 w-4" />
              <span className="sr-only">Open client account actions</span>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-36">
              <DropdownMenuItem
                onClick={(event) => {
                  event.stopPropagation()
                  setShowEdit(true)
                }}
              >
                <Edit className="h-4 w-4" />
                Edit
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                className="text-orange-600"
                onClick={(event) => {
                  event.stopPropagation()
                  onArchive()
                }}
              >
                <Archive className="h-4 w-4" />
                Archive
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          {account.business_type && (
            <Badge className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
              {BUSINESS_TYPE_LABELS[account.business_type] ?? account.business_type}
            </Badge>
          )}
          {account.is_archived && (
            <Badge className="rounded-full bg-orange-50 px-2 py-0.5 text-xs font-medium text-orange-700">
              Archived
            </Badge>
          )}
        </div>

        <button
          type="button"
          onClick={onOpen}
          className="mt-4 flex w-full cursor-pointer items-center gap-4 border-t border-slate-100 pt-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2"
        >
          <span className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
            <FileText className="h-3.5 w-3.5 text-slate-400" />
            {account.report_count.toLocaleString()} report{account.report_count === 1 ? '' : 's'}
          </span>
          {account.last_report_at && (
            <span className="flex min-w-0 items-center gap-1.5 text-xs text-slate-500">
              <Clock className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span className="truncate">
                {formatDistanceToNow(new Date(account.last_report_at), { addSuffix: true })}
              </span>
            </span>
          )}
        </button>
      </article>

      <ClientAccountModal
        open={showEdit}
        onClose={() => setShowEdit(false)}
        existingAccount={account}
      />
    </>
  )
}
