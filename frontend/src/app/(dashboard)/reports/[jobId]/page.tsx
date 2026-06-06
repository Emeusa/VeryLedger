import Link from 'next/link'
import { redirect } from 'next/navigation'
import { Clock, FileWarning, RefreshCw } from 'lucide-react'
import { AllTransactionsTable } from '@/components/report/AllTransactionsTable'
import { CategoryDeepDive } from '@/components/report/CategoryDeepDive'
import { CashFlowSummary } from '@/components/report/CashFlowSummary'
import { ExpenseBreakdown } from '@/components/report/ExpenseBreakdown'
import { ExportButton } from '@/components/report/ExportButton'
import { GamblingWidget } from '@/components/report/GamblingWidget'
import { IncomeBreakdown } from '@/components/report/IncomeBreakdown'
import { ReferenceTransferBanner } from '@/components/report/ReferenceTransferBanner'
import { UnresolvedList } from '@/components/report/UnresolvedList'
import { StatusBadge } from '@/components/shared/StatusBadge'
import { buttonVariants } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { createClient } from '@/lib/supabase/server'
import type { FullReport } from '@/lib/types/report'
import type { StatementJob } from '@/lib/types/statement'

interface PageProps {
  params: Promise<{ jobId: string }>
}

async function fetchJson<T>(url: string, token?: string): Promise<T> {
  const response = await fetch(url, {
    cache: 'no-store',
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  })

  if (!response.ok) {
    throw new Error(`Request failed with status ${response.status}`)
  }

  return response.json()
}

function WaitingState({ job }: { job: StatementJob }) {
  return (
    <div className="mx-auto max-w-2xl">
      <Card className="rounded-lg border border-slate-200 bg-white">
        <CardContent className="flex flex-col items-center p-10 text-center">
          <div className="mb-5 flex h-14 w-14 items-center justify-center rounded-lg bg-blue-50">
            <Clock className="h-7 w-7 animate-pulse text-blue-600" />
          </div>
          <StatusBadge status={job.status} />
          <h1 className="mt-4 text-2xl font-bold text-slate-900">Report is not ready yet</h1>
          <p className="mt-2 max-w-md text-sm text-slate-500">
            Your statement is still being processed. This page will show the full report once
            analysis is complete.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link href="/dashboard" className={buttonVariants()}>
              Back to dashboard
            </Link>
            <Link href="/upload" className={buttonVariants({ variant: 'outline' })}>
              Upload another
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

function ErrorState({ message }: { message: string }) {
  return (
    <div className="mx-auto max-w-2xl">
      <Card className="rounded-lg border border-red-200 bg-white">
        <CardContent className="flex flex-col items-center p-10 text-center">
          <div className="mb-5 flex h-14 w-14 items-center justify-center rounded-lg bg-red-50">
            <FileWarning className="h-7 w-7 text-red-600" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900">Report unavailable</h1>
          <p className="mt-2 max-w-md text-sm text-slate-500">{message}</p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link href="/dashboard" className={buttonVariants()}>
              Back to dashboard
            </Link>
            <Link href="/upload" className={buttonVariants({ variant: 'outline' })}>
              <RefreshCw className="mr-2 h-4 w-4" />
              Try another upload
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

export default async function ReportPage({ params }: PageProps) {
  const { jobId } = await params
  const supabase = await createClient()
  const {
    data: { session },
  } = await supabase.auth.getSession()

  if (!session) {
    redirect('/login')
  }

  const apiUrl = process.env.NEXT_PUBLIC_API_URL
  if (!apiUrl) {
    return <ErrorState message="The backend API URL is not configured." />
  }

  let job: StatementJob
  try {
    job = await fetchJson<StatementJob>(`${apiUrl}/statements/jobs/${jobId}`, session.access_token)
  } catch {
    return <ErrorState message="We could not load this report job. Please try again later." />
  }

  if (job.status === 'pending' || job.status === 'processing') {
    return <WaitingState job={job} />
  }

  if (job.status === 'failed') {
    return <ErrorState message={job.error || 'Statement processing failed. Please upload the file again.'} />
  }

  if (job.status !== 'completed') {
    return <ErrorState message="This report is no longer available." />
  }

  let report: FullReport
  try {
    const download = await fetchJson<{ download_url: string }>(
      `${apiUrl}/statements/jobs/${jobId}/download/json`,
      session.access_token
    )
    report = await fetchJson<FullReport>(download.download_url)
  } catch {
    return <ErrorState message="The completed report could not be downloaded. Please try again later." />
  }

  const cashFlow = report.cash_flow_statement
  const reportTitle = job.report_name?.trim() || 'Statement report'
  const showFilename = Boolean(job.report_name?.trim())

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold text-slate-900">{reportTitle}</h1>
            <StatusBadge status={job.status} />
          </div>
          <p className="mt-2 text-sm text-slate-500">
            {cashFlow.account.platform} account ending {cashFlow.account.number} - {cashFlow.period.label}
          </p>
          {showFilename && (
            <p className="mt-1 text-xs text-slate-500">File: {job.filename}</p>
          )}
        </div>
        <ExportButton jobId={jobId} />
      </div>

      <ReferenceTransferBanner jobId={jobId} />

      <CashFlowSummary cashFlow={cashFlow} />

      <div className="grid gap-6 xl:grid-cols-2">
        <IncomeBreakdown breakdown={cashFlow.operating.income_breakdown} />
        <ExpenseBreakdown breakdown={cashFlow.operating.expense_breakdown} />
      </div>

      <CategoryDeepDive
        cashFlow={cashFlow}
        jobId={jobId}
        reportLabel={job.report_name?.trim() || job.filename || reportTitle}
        transactions={report.transactions}
      />

      <AllTransactionsTable jobId={jobId} transactions={report.transactions} />

      <GamblingWidget gambling={cashFlow.gambling} />
      <UnresolvedList jobId={jobId} unresolved={cashFlow.unresolved} transactions={report.transactions} />
    </div>
  )
}
