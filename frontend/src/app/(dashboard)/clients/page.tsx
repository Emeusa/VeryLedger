'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Archive, FolderOpen, Plus, Search } from 'lucide-react'
import { useRouter } from 'next/navigation'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { ClientAccountCard } from '@/components/client-accounts/ClientAccountCard'
import { ClientAccountModal } from '@/components/client-accounts/ClientAccountModal'
import { clientAccountsApi } from '@/lib/api/statements'
import { Features, useFeatureFlags } from '@/lib/context/FeatureFlagContext'

export default function ClientsPage() {
  const router = useRouter()
  const queryClient = useQueryClient()
  const { isLoading: flagsLoading, isEnabled } = useFeatureFlags()
  const isEnabledForClientAccounts = isEnabled(Features.CLIENT_ACCOUNTS)
  const [search, setSearch] = useState('')
  const [showArchived, setShowArchived] = useState(false)
  const [showCreateModal, setShowCreateModal] = useState(false)

  const { data, isLoading } = useQuery({
    queryKey: ['client-accounts', search, showArchived],
    queryFn: () => clientAccountsApi.list(search.trim() || undefined, showArchived),
    enabled: isEnabledForClientAccounts,
    staleTime: 60 * 1000,
  })

  const archiveMutation = useMutation({
    mutationFn: (id: string) => clientAccountsApi.archive(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['client-accounts'] })
      toast.success('Client account archived')
    },
    onError: (error) => {
      toast.error(error instanceof Error ? error.message : 'Could not archive client account')
    },
  })

  if (flagsLoading) {
    return (
      <div className="space-y-6">
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-2">
            <Skeleton className="h-8 w-48" />
            <Skeleton className="h-4 w-64" />
          </div>
          <Skeleton className="h-8 w-40" />
        </div>
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-44 rounded-lg" />
          ))}
        </div>
      </div>
    )
  }

  if (!isEnabledForClientAccounts) {
    return (
      <div className="flex min-h-[70vh] items-center justify-center">
        <div className="max-w-md text-center">
          <div className="mx-auto mb-5 flex h-14 w-14 items-center justify-center rounded-lg bg-brand-50">
            <FolderOpen className="h-7 w-7 text-brand-600" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Client Accounts</h1>
          <p className="mt-3 text-sm leading-6 text-slate-500">
            Organise statement reports into separate client folders. This is available on the
            Accountant plan.
          </p>
          <Button className="mt-7" onClick={() => router.push('/pricing')}>
            Upgrade to Accountant Plan
          </Button>
        </div>
      </div>
    )
  }

  const accounts = data?.client_accounts ?? []
  const isListLoading = isLoading

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Client Accounts</h1>
          <p className="mt-1 text-sm text-slate-500">
            {accounts.length.toLocaleString()} client{accounts.length === 1 ? '' : 's'}
            {showArchived ? ' including archived' : ''}
          </p>
        </div>
        <Button onClick={() => setShowCreateModal(true)}>
          <Plus className="h-4 w-4" />
          New Client Account
        </Button>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative max-w-sm flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search clients..."
            className="pl-9"
          />
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => setShowArchived((current) => !current)}
          className={showArchived ? 'border-brand-200 text-brand-700' : 'text-slate-600'}
        >
          <Archive className="h-4 w-4" />
          {showArchived ? 'Hide Archived' : 'Show Archived'}
        </Button>
      </div>

      {isListLoading && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-44 rounded-lg" />
          ))}
        </div>
      )}

      {!isListLoading && accounts.length === 0 && (
        <div className="rounded-lg border border-dashed border-slate-200 bg-white px-6 py-16 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-lg bg-slate-100">
            <FolderOpen className="h-6 w-6 text-slate-500" />
          </div>
          <p className="text-sm font-medium text-slate-900">
            {search.trim() ? 'No clients match your search' : 'No client accounts yet'}
          </p>
          <p className="mt-1 text-sm text-slate-500">
            {search.trim()
              ? 'Try a different search term.'
              : 'Create a client account to group reports for one client.'}
          </p>
          {!search.trim() && (
            <Button variant="outline" className="mt-6" onClick={() => setShowCreateModal(true)}>
              <Plus className="h-4 w-4" />
              Create First Client Account
            </Button>
          )}
        </div>
      )}

      {!isListLoading && accounts.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {accounts.map((account) => (
            <ClientAccountCard
              key={account.id}
              account={account}
              onOpen={() => router.push(`/clients/${account.id}`)}
              onArchive={() => archiveMutation.mutate(account.id)}
            />
          ))}
        </div>
      )}

      <ClientAccountModal
        open={showCreateModal}
        onClose={() => setShowCreateModal(false)}
      />
    </div>
  )
}
