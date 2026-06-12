import Link from 'next/link'
import { redirect } from 'next/navigation'
import { Upload } from 'lucide-react'
import { HeadlineCards, type HeadlineMetrics } from '@/components/dashboard/HeadlineCards'
import { RecentStatements } from '@/components/dashboard/RecentStatements'
import { buttonVariants } from '@/components/ui/button'
import { createClient } from '@/lib/supabase/server'
import type { StatementJob } from '@/lib/types/statement'

interface JobsResponse {
  jobs: StatementJob[]
  total: number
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

async function fetchDashboardJobs(apiUrl: string, token: string) {
  const data = await fetchJson<JobsResponse>(`${apiUrl}/statements/jobs?limit=20&offset=0`, token)
  return data.jobs ?? []
}

async function fetchDashboardSummary(apiUrl: string, token: string) {
  return fetchJson<HeadlineMetrics>(`${apiUrl}/dashboard/summary`, token)
}

export default async function DashboardPage() {
  const supabase = await createClient()
  const {
    data: { session },
  } = await supabase.auth.getSession()

  if (!session) {
    redirect('/login')
  }

  const apiUrl = process.env.NEXT_PUBLIC_API_URL
  let jobs: StatementJob[] = []
  let metrics: HeadlineMetrics = {
    latestNetPosition: 0,
    completedStatements: 0,
    pendingReview: 0,
    uploadedThisMonth: 0,
  }
  let jobsError = false
  let metricsError = false

  if (apiUrl) {
    const [jobsResult, metricsResult] = await Promise.allSettled([
      fetchDashboardJobs(apiUrl, session.access_token),
      fetchDashboardSummary(apiUrl, session.access_token),
    ])

    if (jobsResult.status === 'fulfilled') {
      jobs = jobsResult.value
    } else {
      jobsError = true
    }

    if (metricsResult.status === 'fulfilled') {
      metrics = metricsResult.value
    } else {
      metricsError = true
    }
  } else {
    jobsError = true
    metricsError = true
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
          <p className="mt-2 text-sm text-slate-500">
            Track uploaded statements, processing status, and recent report results.
          </p>
        </div>
        <Link href="/upload" className={buttonVariants()}>
          <Upload className="mr-2 h-4 w-4" />
          Upload Statement
        </Link>
      </div>

      {(jobsError || metricsError) && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          {metricsError && jobsError
            ? 'Dashboard data could not be loaded right now. You can still upload a new statement.'
            : metricsError
              ? 'Dashboard headline stats are temporarily unavailable. Recent reports are still shown below.'
              : 'Recent reports are temporarily unavailable. Dashboard headline stats are still shown below.'}
        </div>
      )}

      <HeadlineCards metrics={metrics} />
      <RecentStatements jobs={jobs} />
    </div>
  )
}
