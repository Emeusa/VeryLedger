'use client'

import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  AlertCircle,
  ChevronDown,
  Download,
  FileCode2,
  FileJson,
  FileText,
  Loader2,
  Lock,
  Table2,
} from 'lucide-react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { exportsApi, type ExportGroup } from '@/lib/api/statements'
import { cn } from '@/lib/utils'

const FORMAT_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  pdf: FileText,
  xlsx: Table2,
  csv3: FileText,
  csv4: FileText,
  quickbooks: FileText,
  sage: FileText,
  zoho: FileText,
  ofx: FileCode2,
  qif: FileCode2,
  qbo: FileCode2,
  camt053: FileJson,
  camt054: FileJson,
  bai2: FileText,
}

const PLAN_LABELS: Record<string, string> = {
  free: 'Free',
  business: 'Business',
  practice: 'Practice',
}

interface ExportButtonProps {
  jobId: string
  className?: string
}

function downloadErrorMessage(error: unknown) {
  const message = error instanceof Error ? error.message : ''

  if (
    message.includes('FORMAT_NOT_ON_PLAN') ||
    message.toLowerCase().includes('requires a plan') ||
    message.toLowerCase().includes('current plan')
  ) {
    return 'This format requires a plan upgrade.'
  }

  return 'Download failed. Please try again.'
}

export function ExportButton({ jobId, className }: ExportButtonProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [downloadingFormat, setDownloadingFormat] = useState<string | null>(null)
  const dropdownRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        dropdownRef.current &&
        !dropdownRef.current.contains(event.target as Node)
      ) {
        setIsOpen(false)
      }
    }

    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  const { data: catalog, isError, isLoading } = useQuery({
    queryKey: ['export-catalog', jobId],
    queryFn: () => exportsApi.getCatalog(jobId),
    staleTime: 10 * 60 * 1000,
  })

  const handleDownload = async (formatKey: string) => {
    if (downloadingFormat) return

    setDownloadingFormat(formatKey)
    setIsOpen(false)

    try {
      if (formatKey === 'pdf') {
        await exportsApi.downloadPdf(jobId)
      } else {
        await exportsApi.download(jobId, formatKey)
      }

      toast.success('Download started', {
        description: 'Your file is being downloaded.',
      })
    } catch (error) {
      toast.error('Download failed', {
        description: downloadErrorMessage(error),
      })
    } finally {
      setDownloadingFormat(null)
    }
  }

  const isPdfDownloading = downloadingFormat === 'pdf'

  return (
    <div ref={dropdownRef} className={cn('relative inline-flex', className)}>
      <Button
        onClick={() => handleDownload('pdf')}
        disabled={Boolean(downloadingFormat)}
        className="rounded-r-none bg-brand-600 pr-3 text-white hover:bg-brand-700"
      >
        {isPdfDownloading ? (
          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
        ) : (
          <Download className="mr-2 h-4 w-4" />
        )}
        {isPdfDownloading ? 'Downloading...' : 'Download PDF'}
      </Button>

      <Button
        onClick={() => setIsOpen(current => !current)}
        disabled={Boolean(downloadingFormat)}
        aria-label="Show export formats"
        aria-expanded={isOpen}
        className="rounded-l-none border-l border-brand-500 bg-brand-700 px-2 text-white hover:bg-brand-800"
      >
        <ChevronDown
          className={cn(
            'h-4 w-4 transition-transform duration-150',
            isOpen && 'rotate-180'
          )}
        />
      </Button>

      {isOpen && (
        <div className="absolute right-0 top-full z-50 mt-1 max-h-[calc(100dvh-5rem)] w-[min(calc(100vw-1rem),22rem)] overflow-y-auto rounded-lg border border-slate-300/70 bg-popover shadow-lg">
          {isLoading ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-5 w-5 animate-spin text-slate-400" />
            </div>
          ) : isError ? (
            <div className="flex items-start gap-3 px-4 py-4">
              <AlertCircle className="mt-0.5 h-4 w-4 text-red-500" />
              <div>
                <p className="text-sm font-medium text-slate-800">
                  Formats unavailable
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Could not load export formats. Try again later.
                </p>
              </div>
            </div>
          ) : (
            <div className="py-2">
              {catalog?.groups.map((group: ExportGroup, groupIndex: number) => (
                <div key={group.group}>
                  {groupIndex > 0 && (
                    <div className="mx-3 my-1 h-px bg-slate-100" />
                  )}
                  <div className="px-3 pb-1 pt-2">
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                      {group.group_label}
                    </p>
                  </div>

                  {group.formats.map(format => {
                    const Icon = FORMAT_ICONS[format.key] || FileText
                    const isDownloading = downloadingFormat === format.key

                    if (!format.is_available) {
                      return (
                        <div
                          key={format.key}
                          className="flex cursor-not-allowed items-center gap-3 px-4 py-2.5 opacity-60"
                        >
                          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-100">
                            <Lock className="h-3.5 w-3.5 text-slate-400" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-sm font-medium text-slate-500">
                              {format.label}
                            </p>
                            <p className="text-xs text-slate-400">
                              {PLAN_LABELS[format.required_plan] || format.required_plan} plan required
                            </p>
                          </div>
                        </div>
                      )
                    }

                    return (
                      <button
                        key={format.key}
                        onClick={() => handleDownload(format.key)}
                        disabled={Boolean(downloadingFormat)}
                        className={cn(
                          'flex w-full items-center gap-3 px-4 py-2.5 text-left transition-colors',
                          'hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50'
                        )}
                      >
                        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-brand-50">
                          {isDownloading ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin text-brand-600" />
                          ) : (
                            <Icon className="h-3.5 w-3.5 text-brand-600" />
                          )}
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium text-slate-800">
                            {format.label}
                          </p>
                          <p className="truncate text-xs text-slate-400">
                            {format.description}
                          </p>
                        </div>
                        {isDownloading && (
                          <span className="shrink-0 text-xs font-medium text-brand-600">
                            Downloading...
                          </span>
                        )}
                      </button>
                    )
                  })}
                </div>
              ))}

              <div className="mt-1 border-t border-slate-100 px-4 py-3">
                <p className="text-center text-xs text-slate-400">
                  Locked formats require a plan upgrade.
                </p>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
