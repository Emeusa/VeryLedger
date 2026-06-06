'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useEffect, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Lightbulb } from 'lucide-react'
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

export function ReferenceTransferBanner({ jobId }: ReferenceTransferBannerProps) {
  const router = useRouter()
  const queryClient = useQueryClient()
  const dismissalKey = useMemo(() => `reference-transfer-dismissed:${jobId}`, [jobId])
  const [eligibility, setEligibility] = useState<EligibleReferencesResult | null>(null)
  const [dismissed, setDismissed] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [appliedSummary, setAppliedSummary] = useState<AppliedSummary | null>(null)

  useEffect(() => {
    let cancelled = false

    async function loadEligibility() {
      try {
        await Promise.resolve()
        const isDismissed = window.sessionStorage.getItem(dismissalKey) === 'true'
        const result = await statementsApi.findEligibleReferences(jobId)

        if (!cancelled) {
          setDismissed(isDismissed)
          setEligibility(result)
        }
      } catch {
        if (!cancelled) {
          setEligibility(null)
        }
      }
    }

    loadEligibility()

    return () => {
      cancelled = true
    }
  }, [dismissalKey, jobId])

  const eligibleReferences = eligibility?.eligible_references ?? []
  const suggestedReference = eligibleReferences[0]
  const appliedReference = eligibility?.applied_reference as AppliedReference | undefined
  const alreadyApplied = Boolean(eligibility?.already_applied || appliedSummary)

  const handleDismiss = () => {
    window.sessionStorage.setItem(dismissalKey, 'true')
    setDismissed(true)
  }

  const handleApplied = (count: number, referenceLabel: string) => {
    setAppliedSummary({ count, referenceLabel })
    setModalOpen(false)
    queryClient.invalidateQueries({ queryKey: ['report', jobId] })
    queryClient.invalidateQueries({ queryKey: ['statement-job', jobId] })
    queryClient.invalidateQueries({ queryKey: ['reference-transfer', jobId] })
    queryClient.invalidateQueries({ queryKey: ['statements'] })
    router.refresh()
    window.setTimeout(() => router.refresh(), 1500)
    toast.success(`${count.toLocaleString()} transactions pre-classified. Review them in the transactions view.`)
  }

  if (alreadyApplied) {
    const count = appliedSummary?.count ?? appliedReference?.pre_classified_count ?? 0
    const label = appliedSummary?.referenceLabel ?? formatPeriod(
      appliedReference?.period_start,
      appliedReference?.period_end
    )

    return (
      <Link
        href={`/reports/${jobId}/transactions?pre_classified_from_reference=true`}
        className="flex items-start gap-3 rounded-lg border border-green-200 bg-green-50 p-4 text-green-900 transition hover:border-green-300 hover:bg-green-100/70"
      >
        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-green-700" />
        <span>
          <span className="block font-medium">Pre-classified from {label} statement</span>
          <span className="mt-1 block text-sm text-green-800">
            {count.toLocaleString()} transactions were pre-filled
          </span>
        </span>
      </Link>
    )
  }

  if (!eligibility?.has_eligible || dismissed || !suggestedReference) return null

  return (
    <>
      <div className="flex flex-col gap-4 rounded-lg border border-blue-200 bg-blue-50 p-4 text-blue-950 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <Lightbulb className="mt-0.5 h-5 w-5 shrink-0 text-blue-700" />
          <div>
            <p className="font-medium">You have previous statements for this account</p>
            <p className="mt-1 text-sm text-blue-800">
              Pre-classify this statement using your{' '}
              {formatPeriod(suggestedReference.period_start, suggestedReference.period_end)} classifications.
            </p>
          </div>
        </div>
        <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
          <Button size="sm" onClick={() => setModalOpen(true)}>
            See how many will be classified
          </Button>
          <Button size="sm" variant="outline" onClick={handleDismiss}>
            Dismiss
          </Button>
        </div>
      </div>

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
