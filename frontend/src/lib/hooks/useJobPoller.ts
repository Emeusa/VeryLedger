import { useEffect, useRef, useCallback } from 'react'
import { useUploadStore } from '@/lib/store/uploadStore'
import { statementsApi } from '@/lib/api/statements'

const POLL_INTERVAL_MS = 3000  // poll every 3 seconds
const MAX_POLL_TIME_MS = 10 * 60 * 1000  // stop after 10 minutes

interface UseJobPollerOptions {
  onComplete?: (jobId: string) => void
  onError?: (error: string) => void
}

export function useJobPoller({ onComplete, onError }: UseJobPollerOptions = {}) {
  const { jobId, setJobStatus, setError } = useUploadStore()
  const intervalRef = useRef<NodeJS.Timeout | null>(null)
  const startTimeRef = useRef<number | null>(null)

  const stopPolling = useCallback(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current)
      intervalRef.current = null
    }
  }, [])

  const pollStatus = useCallback(async () => {
    if (!jobId) return

    // Safety - stop after max poll time
    if (startTimeRef.current && Date.now() - startTimeRef.current > MAX_POLL_TIME_MS) {
      stopPolling()
      setError('Processing is taking too long. Please refresh the page.')
      return
    }

    try {
      const job = await statementsApi.getJobStatus(jobId)
      setJobStatus(job.status)

      if (job.status === 'completed') {
        stopPolling()
        onComplete?.(jobId)
      } else if (job.status === 'failed') {
        stopPolling()
        const errorMsg = job.error || 'Processing failed. Please try again.'
        setError(errorMsg)
        onError?.(errorMsg)
      }
    } catch {
      // Network errors - keep polling, do not stop
    }
  }, [jobId, setJobStatus, setError, stopPolling, onComplete, onError])

  useEffect(() => {
    if (!jobId) return
    startTimeRef.current = Date.now()
    pollStatus() // poll immediately
    intervalRef.current = setInterval(pollStatus, POLL_INTERVAL_MS)
    return stopPolling
  }, [jobId, pollStatus, stopPolling])

  return { stopPolling }
}
