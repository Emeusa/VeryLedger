'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import type { ReactNode } from 'react'
import { useMemo, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertCircle, CheckCircle2, History, Lightbulb, Loader2 } from 'lucide-react'
import { toast } from 'sonner'
import { ReferenceTransferModal } from '@/components/report/ReferenceTransferModal'
import { Button } from '@/components/ui/button'
import { statementsApi } from '@/lib/api/statements'

type EligibleReferencesResult = Awaited<ReturnType<typeof statementsApi.findEligibleReferences>>

interface AppliedReference {
  reference_job_id?: string
  period_start?: string | null
  period_end?: string | null
  pre_classified_count?: number
  coverage_pct?: number
  applied_at?: string
}

interface AppliedSummary {
  count: number
  referenceLabel: string
}

interface ReferenceTransferBannerProps {
  jobId: string
}

function formatDate(value?: string | null) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value

  return new Intl.DateTimeFormat('en-NG', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(date)
}

function formatPeriod(start?: string | null, end?: string | null) {
  if (!start && !end) return 'previous'
  return `${formatDate(start)} to ${formatDate(end)}`
}

function Panel({
  icon,
  title,
  description,
  action,
  tone = 'neutral',
}: {
  icon: ReactNode
  title: string
  description: string
  action?: ReactNode
  tone?: 'neutral' | 'success' | 'info' | 'warning'
}) {
  const styles = {
    neutral: 'border-slate-300/70 bg-card text-slate-900',
    success: 'border-green-200 bg-green-50 text-green-900',
    info: 'border-blue-200 bg-blue-50 text-blue-950',
    warning: 'border-amber-200 bg-amber-50 text-amber-950',
  }[tone]

  return (
    <div className={`flex flex-col gap-4 rounded-lg border p-4 sm:flex-row sm:items-center sm:justify-between ${styles}`}>
      <div className="flex min-w-0 items-start gap-3">
        <div className="mt-0.5 shrink-0">{icon}</div>
        <div className="min-w-0">
          <p className="font-medium">{title}</p>
          <p className="mt-1 max-w-3xl text-sm leading-5 opacity-85">{description}</p>
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function ReferenceTransferBanner({ jobId }: ReferenceTransferBannerProps) {
  const router = useRouter()
  const queryClient = useQueryClient()
  const [modalOpen, setModalOpen] = useState(false)
  const [appliedSummary, setAppliedSummary] = useState<AppliedSummary | null>(null)

  const query = useQuery<EligibleReferencesResult>({
    queryKey: ['reference-transfer', jobId],
    queryFn: () => statementsApi.findEligibleReferences(jobId),
    retry: false,
    staleTime: 2 * 60 * 1000,
  })

  const eligibility = query.data
  const eligibleReferences = eligibility?.eligible_references ?? []
  const suggestedReference = eligibleReferences[0]
  const appliedReference = eligibility?.applied_reference as AppliedReference | undefined
  const alreadyApplied = Boolean(eligibility?.already_applied || appliedSummary)

  const appliedLabel = useMemo(() => (
    appliedSummary?.referenceLabel ?? formatPeriod(
      appliedReference?.period_start,
      appliedReference?.period_end
    )
  ), [appliedReference?.period_end, appliedReference?.period_start, appliedSummary?.referenceLabel])

  const handleApplied = (count: number, referenceLabel: string) => {
    setAppliedSummary({ count, referenceLabel })
    setModalOpen(false)
    queryClient.invalidateQueries({ queryKey: ['reference-transfer', jobId] })
    queryClient.invalidateQueries({ queryKey: ['statements'] })
    router.refresh()
    toast.success(`${count.toLocaleString()} transactions pre-classified`)
  }

  if (query.isLoading) {
    return (
      <Panel
        icon={<Loader2 className="h-5 w-5 animate-spin text-slate-500" />}
        title="Checking statement-to-statement classification"
        description="VeryLedger is checking whether this account has a previous completed statement that can help pre-classify this report."
      />
    )
  }

  if (query.isError) {
    const message = query.error instanceof Error
      ? query.error.message
      : 'Could not check previous statements.'

    return (
      <Panel
        tone="warning"
        icon={<AlertCircle className="h-5 w-5 text-amber-700" />}
        title="Statement-to-statement check unavailable"
        description={message}
        action={
          <Button size="sm" variant="outline" onClick={() => query.refetch()}>
            Retry
          </Button>
        }
      />
    )
  }

  if (alreadyApplied) {
    const count = appliedSummary?.count ?? appliedReference?.pre_classified_count ?? 0

    return (
      <Link href={`/reports/${jobId}/transactions?pre_classified_from_reference=true`}>
        <Panel
          tone="success"
          icon={<CheckCircle2 className="h-5 w-5 text-green-700" />}
          title={`Pre-classified from ${appliedLabel} statement`}
          description={`${count.toLocaleString()} transactions were pre-filled from a previous completed report.`}
        />
      </Link>
    )
  }

  if (!eligibility?.has_eligible || !suggestedReference) {
    return (
      <Panel
        icon={<History className="h-5 w-5 text-slate-500" />}
        title="Statement-to-statement classification"
        description="No previous completed statement for this same account is available yet. Upload another period for this account to use reference classification later."
        action={
          <Link href="/upload">
            <Button size="sm" variant="outline">Upload statement</Button>
          </Link>
        }
      />
    )
  }

  return (
    <>
      <Panel
        tone="info"
        icon={<Lightbulb className="h-5 w-5 text-blue-700" />}
        title="Previous statement available for this account"
        description={`Use your ${formatPeriod(suggestedReference.period_start, suggestedReference.period_end)} classifications to pre-fill matching transactions in this report.`}
        action={
          <Button size="sm" onClick={() => setModalOpen(true)}>
            Review matches
          </Button>
        }
      />

      <ReferenceTransferModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onApplied={handleApplied}
        jobId={jobId}
        eligibleReferences={eligibleReferences}
      />
    </>
  )
}
