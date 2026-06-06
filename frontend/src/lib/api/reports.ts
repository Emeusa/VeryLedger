import type { FullReport } from '@/lib/types/report'

export const reportsApi = {
  // Reports come from presigned S3/R2 URLs - fetch directly.
  getFullReport: async (downloadUrl: string): Promise<FullReport> => {
    const response = await fetch(downloadUrl)

    if (!response.ok) {
      throw new Error('Failed to fetch report')
    }

    return response.json()
  },
}
