'use client'

import { ExportButton } from './ExportButton'

interface Props {
  jobId: string
}

export function DownloadButtons({ jobId }: Props) {
  return <ExportButton jobId={jobId} />
}
