import { Badge } from '@/components/ui/badge'
import type { JobStatus } from '@/lib/types/statement'

const statusConfig: Record<JobStatus, { label: string; className: string }> = {
  pending: { label: 'Pending', className: 'bg-yellow-100 text-yellow-800' },
  processing: { label: 'Processing', className: 'bg-blue-100 text-blue-800' },
  completed: { label: 'Complete', className: 'bg-green-100 text-green-800' },
  failed: { label: 'Failed', className: 'bg-red-100 text-red-800' },
  expired: { label: 'Expired', className: 'bg-slate-100 text-slate-600' },
}

export function StatusBadge({ status }: { status: JobStatus }) {
  const config = statusConfig[status]
  return (
    <Badge className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${config.className}`}>
      {config.label}
    </Badge>
  )
}
