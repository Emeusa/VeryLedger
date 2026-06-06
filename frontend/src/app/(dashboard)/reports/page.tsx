import Link from 'next/link'
import { redirect } from 'next/navigation'
import { Upload } from 'lucide-react'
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

async function fetchReportJobs(apiUrl: string, token: string) {
  const data = await fetchJson<JobsResponse>(`${apiUrl}/statements/jobs?limit=100&offset=0`, token)
  return data.jobs ?? []
}

export default async function ReportsPage() {
  const supabase = await createClient()
  const {
    data: { session },
  } = await supabase.auth.getSession()

  if (!session) {
    redirect('/login')
  }

  const apiUrl = process.env.NEXT_PUBLIC_API_URL
  let jobs: StatementJob[] = []
  let loadError = false

  if (apiUrl) {
    try {
      jobs = await fetchReportJobs(apiUrl, session.access_token)
    } catch {
      loadError = true
    }
  } else {
    loadError = true
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Reports</h1>
          <p className="mt-2 text-sm text-slate-500">
            Review uploaded statements, processing progress, and completed report results.
          </p>
        </div>
        <Link href="/upload" className={buttonVariants()}>
          <Upload className="mr-2 h-4 w-4" />
          Upload Statement
        </Link>
      </div>

      {loadError && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Reports could not be loaded right now. You can still upload a new statement.
        </div>
      )}

      <RecentStatements jobs={jobs} />
    </div>
  )
}
