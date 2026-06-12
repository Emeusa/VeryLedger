import Link from 'next/link'
import { FileText } from 'lucide-react'
import type { StatementJob } from '@/lib/types/statement'
import { Badge } from '@/components/ui/badge'
import { buttonVariants } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { StatusBadge } from '@/components/shared/StatusBadge'
import { cn } from '@/lib/utils/classNames'

function formatDate(value: string) {
  return new Intl.DateTimeFormat('en-NG', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(new Date(value))
}

function clientBadge(job: StatementJob) {
  if (!job.client_account_id) {
    return {
      label: 'Unassigned',
      className: 'border-slate-200 bg-slate-100 text-slate-600',
      style: undefined,
    }
  }

  const cleanedName = job.client_account_name?.trim()
  const firstName = cleanedName ? cleanedName.split(/\s+/)[0] : '-'
  const colour = job.client_account_colour || '#64748b'

  return {
    label: firstName,
    className: 'border bg-white text-slate-800',
    style: {
      borderColor: `${colour}66`,
      backgroundColor: `${colour}14`,
    },
  }
}

function transactionCount(job: StatementJob) {
  return job.summary?.transaction_count ?? job.transaction_count ?? 0
}

function reconciliationStatus(job: StatementJob) {
  return job.summary?.reconciliation_status ?? job.reconciliation_status ?? 'Pending'
}

function reportTitle(job: StatementJob) {
  return job.report_name?.trim() || job.filename
}

export function RecentStatements({ jobs }: { jobs: StatementJob[] }) {
  return (
    <Card className="border-slate-300/70 bg-card">
      <CardHeader className="border-b border-slate-300/70 bg-slate-100/60">
        <CardTitle>Recent reports</CardTitle>
      </CardHeader>
      <CardContent className="p-0">
        {jobs.length === 0 ? (
          <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
            <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-lg bg-slate-100">
              <FileText className="h-6 w-6 text-slate-500" />
            </div>
            <p className="text-sm font-medium text-slate-900">No statements yet</p>
            <p className="mt-1 max-w-sm text-sm text-slate-500">
              Upload your first statement to generate a financial report.
            </p>
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Date uploaded</TableHead>
                <TableHead>Filename</TableHead>
                <TableHead>Client</TableHead>
                <TableHead>Transactions</TableHead>
                <TableHead>Reconciliation</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.map((job) => {
                const client = clientBadge(job)
                const title = reportTitle(job)
                const hasCustomName = title !== job.filename

                return (
                  <TableRow key={job.job_id}>
                    <TableCell className="text-slate-600">{formatDate(job.created_at)}</TableCell>
                    <TableCell className="max-w-72">
                      <p className="truncate font-medium text-slate-900">{title}</p>
                      {hasCustomName && (
                        <p className="mt-1 truncate text-xs text-slate-500">{job.filename}</p>
                      )}
                    </TableCell>
                    <TableCell>
                      <Badge
                        className={cn('rounded-full px-2.5 py-0.5 text-xs font-medium', client.className)}
                        style={client.style}
                      >
                        {client.label}
                      </Badge>
                    </TableCell>
                    <TableCell>{transactionCount(job).toLocaleString()}</TableCell>
                    <TableCell className="text-slate-600">{reconciliationStatus(job)}</TableCell>
                    <TableCell>
                      <StatusBadge status={job.status} />
                    </TableCell>
                    <TableCell className="text-right">
                      {job.status === 'completed' ? (
                        <Link
                          href={`/reports/${job.job_id}`}
                          className={cn(buttonVariants({ size: 'sm', variant: 'outline' }))}
                        >
                          View Report
                        </Link>
                      ) : (
                        <span className="text-sm text-slate-500">Processing...</span>
                      )}
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  )
}
