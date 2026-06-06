'use client'

import { useCallback, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import { useRouter } from 'next/navigation'
import { Upload, FileText, AlertCircle, CheckCircle2 } from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import { toast } from 'sonner'
import { cn } from '@/lib/utils/classNames'
import { statementsApi } from '@/lib/api/statements'
import { useUploadStore } from '@/lib/store/uploadStore'
import { useJobPoller } from '@/lib/hooks/useJobPoller'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Progress } from '@/components/ui/progress'
import { ProcessingStatus } from './ProcessingStatus'

const ACCEPTED_TYPES = {
  'application/pdf': ['.pdf'],
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
}

const SUPPORTED_PLATFORMS = [
  'OPay', 'PalmPay', 'Moniepoint', 'Kuda',
  'Access Bank', 'GTBank', 'Zenith Bank',
  'First Bank', 'UBA', 'Wema Bank'
]

interface DropZoneProps {
  clientAccountId?: string | null
}

export function DropZone({ clientAccountId }: DropZoneProps) {
  const router = useRouter()
  const [reportName, setReportName] = useState('')
  const {
    jobId, jobStatus, filename, uploadProgress,
    isUploading, error, startUpload, setProgress,
    setJobId, setError, reset
  } = useUploadStore()

  useJobPoller({
    onComplete: (id) => {
      setTimeout(() => router.push(`/reports/${id}`), 1500)
    },
    onError: (err) => {
      toast.error('Processing failed', {
        description: err,
      })
    }
  })

  const handleUpload = useCallback(async (file: File) => {
    if (file.size > 10 * 1024 * 1024) {
      setError('File is too large. Maximum size is 10MB.')
      return
    }

    startUpload(file.name)

    let simulatedProgress = 0
    const progressInterval = setInterval(() => {
      simulatedProgress = Math.min(simulatedProgress + 10, 90)
      setProgress(simulatedProgress)
    }, 200)

    try {
      const response = await statementsApi.upload(file, reportName, clientAccountId)
      clearInterval(progressInterval)
      setJobId(response.job_id)

      toast.success('Upload successful', {
        description: 'Your statement is being processed...',
      })
    } catch (err: unknown) {
      clearInterval(progressInterval)
      const message = err instanceof Error ? err.message : 'Upload failed. Please try again.'
      setError(message)
      toast.error('Upload failed', {
        description: message,
      })
    }
  }, [clientAccountId, reportName, startUpload, setProgress, setJobId, setError])

  const { getRootProps, getInputProps, isDragActive, isDragReject } = useDropzone({
    onDrop: (files) => files[0] && handleUpload(files[0]),
    accept: ACCEPTED_TYPES,
    maxFiles: 1,
    disabled: isUploading || !!jobId,
  })

  // Show processing status after upload.
  if (jobId) {
    return <ProcessingStatus jobId={jobId} status={jobStatus} filename={filename} />
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <Label htmlFor="report-name">Report name</Label>
        <Input
          id="report-name"
          className="mt-2"
          maxLength={120}
          placeholder="Example: March business cash flow"
          value={reportName}
          onChange={(event) => setReportName(event.target.value)}
          disabled={isUploading}
        />
        <p className="mt-2 text-xs text-slate-500">
          Optional. Leave blank to use the original filename.
        </p>
      </div>

      {/* Drop zone */}
      <div
        {...getRootProps()}
        className={cn(
          'border-2 border-dashed rounded-2xl p-12 text-center cursor-pointer transition-all duration-200',
          isDragActive && !isDragReject && 'border-blue-400 bg-blue-50',
          isDragReject && 'border-red-400 bg-red-50',
          !isDragActive && !error && 'border-slate-200 bg-white hover:border-blue-300 hover:bg-slate-50',
          error && 'border-red-300 bg-red-50',
          isUploading && 'pointer-events-none opacity-75'
        )}
      >
        <input {...getInputProps()} />

        <AnimatePresence mode="wait">
          {isUploading ? (
            <motion.div
              key="uploading"
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
              className="space-y-4"
            >
              <Upload className="w-12 h-12 text-blue-500 mx-auto animate-bounce" />
              <p className="text-slate-700 font-medium">Uploading {filename}...</p>
              <Progress value={uploadProgress} className="w-48 mx-auto" />
            </motion.div>
          ) : error ? (
            <motion.div
              key="error"
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
              className="space-y-4"
            >
              <AlertCircle className="w-12 h-12 text-red-500 mx-auto" />
              <p className="text-red-700 font-medium">{error}</p>
              <Button variant="outline" size="sm" onClick={(e) => { e.stopPropagation(); reset() }}>
                Try again
              </Button>
            </motion.div>
          ) : (
            <motion.div
              key="idle"
              initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
              className="space-y-4"
            >
              <div className="w-16 h-16 bg-blue-50 rounded-full flex items-center justify-center mx-auto">
                <FileText className="w-8 h-8 text-blue-500" />
              </div>
              <div>
                <p className="text-slate-900 font-semibold text-lg">
                  {isDragActive ? 'Drop your statement here' : 'Upload your bank statement'}
                </p>
                <p className="text-slate-500 mt-1">
                  Drag and drop, or click to browse
                </p>
              </div>
              <p className="text-xs text-slate-400">
                PDF or Excel (.xlsx) - Maximum 10MB
              </p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Supported platforms */}
      <div>
        <p className="text-xs text-slate-500 text-center mb-3">Supported platforms</p>
        <div className="flex flex-wrap justify-center gap-2">
          {SUPPORTED_PLATFORMS.map(platform => (
            <span
              key={platform}
              className="px-3 py-1 bg-slate-100 text-slate-600 text-xs rounded-full font-medium"
            >
              {platform}
            </span>
          ))}
        </div>
      </div>

      {/* Security note */}
      <div className="flex items-start gap-2 p-4 bg-green-50 rounded-lg">
        <CheckCircle2 className="w-4 h-4 text-green-600 mt-0.5 flex-shrink-0" />
        <p className="text-xs text-green-700">
          Your statement is processed securely. The original file is permanently deleted
          after analysis. We never store your raw financial data.
        </p>
      </div>
    </div>
  )
}
