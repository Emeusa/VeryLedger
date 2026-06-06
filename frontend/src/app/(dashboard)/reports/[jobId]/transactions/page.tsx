import Link from 'next/link'

interface TransactionsPageProps {
  params: Promise<{
    jobId: string
  }>
}

export default async function TransactionsPage({ params }: TransactionsPageProps) {
  const { jobId } = await params

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-medium text-slate-500">Transactions</p>
        <h1 className="mt-2 text-2xl font-bold text-slate-900">Transaction list</h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-600">
          Transactions for job {jobId} will appear here after the report viewer is
          connected to the backend JSON report.
        </p>
      </div>

      <div className="card p-6">
        <h2 className="text-lg font-semibold text-slate-900">Transaction table pending</h2>
        <p className="mt-2 text-sm text-slate-600">
          This route is intentionally minimal for now so the frontend can compile
          while the full transaction filters, classification modal, and table are
          implemented.
        </p>
        <Link
          href={`/reports/${jobId}`}
          className="mt-5 inline-flex items-center rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
        >
          Back to report
        </Link>
      </div>
    </div>
  )
}
