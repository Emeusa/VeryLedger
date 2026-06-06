import { CheckCircle2, Clock, Loader2, XCircle } from 'lucide-react'
import { motion } from 'framer-motion'
import type { JobStatus } from '@/lib/types/statement'

interface ProcessingStatusProps {
  jobId: string
  status: JobStatus | null
  filename: string | null
}

const STATUS_LABELS: Record<JobStatus, string> = {
  pending: 'Waiting to process',
  processing: 'Processing statement',
  completed: 'Analysis complete',
  failed: 'Processing failed',
  expired: 'Job expired',
}

export function ProcessingStatus({ jobId, status, filename }: ProcessingStatusProps) {
  const currentStatus = status ?? 'pending'
  const isWorking = currentStatus === 'pending' || currentStatus === 'processing'
  const isCompleted = currentStatus === 'completed'
  const isFailed = currentStatus === 'failed' || currentStatus === 'expired'

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
      <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-full bg-slate-50">
        {isCompleted ? (
          <motion.div
            initial={{ scale: 0.8, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ type: 'spring', stiffness: 300, damping: 18 }}
          >
            <CheckCircle2 className="h-9 w-9 text-green-600" />
          </motion.div>
        ) : isFailed ? (
          <XCircle className="h-9 w-9 text-red-600" />
        ) : (
          <Loader2 className="h-9 w-9 animate-spin text-blue-600" />
        )}
      </div>

      <h2 className="text-xl font-semibold text-slate-900">
        {STATUS_LABELS[currentStatus]}
      </h2>
      <p className="mt-2 text-sm text-slate-500">
        {filename ? `File: ${filename}` : `Job ID: ${jobId}`}
      </p>

      {isWorking && (
        <div className="mt-6 rounded-lg bg-blue-50 p-4 text-left">
          <div className="flex gap-3">
            <Clock className="mt-0.5 h-4 w-4 flex-shrink-0 text-blue-600" />
            <div>
              <p className="text-sm font-medium text-blue-900">
                Estimated time remaining
              </p>
              <p className="mt-1 text-sm text-blue-700">
                Most statements finish in 1-3 minutes. Large PDF statements can take longer.
              </p>
            </div>
          </div>
        </div>
      )}

      {isCompleted && (
        <p className="mt-4 text-sm text-green-700">
          Redirecting you to the report...
        </p>
      )}

      {isFailed && (
        <p className="mt-4 text-sm text-red-700">
          Please try uploading the file again. If the issue continues, use a clearer PDF or Excel export.
        </p>
      )}
    </div>
  )
}
