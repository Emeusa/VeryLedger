import apiClient from './client'
import type {
  Correction,
  CustomCategoryLabel,
  ReportClassificationRequest,
  ReportClassificationResponse,
  StatementJob,
  UploadResponse,
} from '@/lib/types/statement'

function filenameFromContentDisposition(header: unknown) {
  const value = Array.isArray(header) ? header[0] : String(header ?? '')
  const match = value.match(/filename="?([^";]+)"?/)
  return match?.[1] || 'category_deep_dive.pdf'
}

export interface EligibleReference {
  job_id: string
  period_start: string
  period_end: string
  transaction_count: number
  completed_at: string
  is_stale: boolean
  months_old: number
  staleness_message: string | null
  platform: string
  account_number: string
}

export interface CounterpartyPreview {
  counterparty_name: string
  count: number
  category_display: string
  direction: string
  sample_description: string
}

export interface TransferPreview {
  total_transactions: number
  will_classify_count: number
  will_skip_already_classified: number
  will_skip_deterministic: number
  will_skip_high_confidence: number
  will_skip_no_match: number
  coverage_pct: number
  meets_threshold: boolean
  transactions_to_classify: Array<{
    transaction_id: string
    date: string
    description: string
    debit: number
    credit: number
    current_category: string | null
    new_category: string
    new_category_display: string
    counterparty: string
    mapping_was_user_classified: boolean
  }>
  counterparty_summary: CounterpartyPreview[]
}

export interface ReferenceTransferPreviewResult {
  meets_threshold: boolean
  coverage_pct?: number
  message?: string
  reference_period?: { start: string; end: string; label: string }
  staleness: { is_stale: boolean; months_old: number; staleness_message: string | null }
  preview: TransferPreview
  total_mappings?: number
}

export interface ClientAccount {
  id: string
  name: string
  description: string | null
  colour: string
  business_type: string | null
  contact_name: string | null
  contact_phone: string | null
  cac_number: string | null
  notes: string | null
  is_archived: boolean
  report_count: number
  last_report_at: string | null
  created_at: string
}

export interface CreateClientAccountPayload {
  name: string
  description?: string
  colour: string
  business_type?: string
  contact_name?: string
  contact_phone?: string
  cac_number?: string
  notes?: string
}

export interface ClientAccountJobsResponse {
  jobs: StatementJob[]
  total: number
  client_account_id: string
}

export interface QueueItem {
  id: string
  transaction_id: string
  job_id: string
  client_account_id: string | null
  trans_date: string | null
  description_raw: string | null
  counterparty_name: string | null
  counterparty_bank: string | null
  direction: 'credit' | 'debit' | 'unknown'
  debit: number
  credit: number
  amount: number
  transaction_type: string | null
  current_category: string | null
  classification_note: string | null
  confidence: 'high' | 'medium' | 'low' | string | null
  is_large_amount: boolean
  days_old: number
  age_status: 'normal' | 'warning' | 'critical'
  created_at: string | null
}

export interface QueueGroup {
  client_account_id: string
  client_account_name: string
  client_account_colour: string
  items: QueueItem[]
  count: number
  total_amount: number
}

export interface QueueClientCount {
  client_account_id: string
  client_account_name: string
  client_account_colour: string
  count: number
}

export interface ReviewQueueResponse {
  total: number
  limit: number
  offset: number
  groups: QueueGroup[]
  client_counts: QueueClientCount[]
  sort_by: 'amount_desc' | 'date_asc' | 'date_desc'
}

export interface ExportFormat {
  key: string
  label: string
  description: string
  extension: string
  is_available: boolean
  required_plan: 'free' | 'business' | 'practice'
}

export interface ExportGroup {
  group: string
  group_label: string
  formats: ExportFormat[]
}

export const CLIENT_ACCOUNT_COLOURS = [
  '#3b82f6', '#10b981', '#f59e0b', '#ef4444',
  '#8b5cf6', '#06b6d4', '#f97316', '#84cc16',
  '#ec4899', '#14b8a6', '#6366f1', '#78716c',
] as const

export const CLIENT_BUSINESS_TYPES = [
  'retail', 'service', 'manufacturing', 'hospitality',
  'agriculture', 'technology', 'healthcare', 'education',
  'construction', 'logistics', 'other',
] as const

export const statementsApi = {
  upload: async (
    file: File,
    reportName?: string,
    clientAccountId?: string | null
  ): Promise<UploadResponse> => {
    const formData = new FormData()
    formData.append('file', file)
    const cleanedReportName = reportName?.trim()

    if (cleanedReportName) {
      formData.append('report_name', cleanedReportName)
    }
    if (clientAccountId) {
      formData.append('client_account_id', clientAccountId)
    }

    const { data } = await apiClient.post<UploadResponse>(
      '/statements/upload',
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120000,
      }
    )

    return data
  },

  getJobStatus: async (jobId: string): Promise<StatementJob> => {
    const { data } = await apiClient.get<StatementJob>(`/statements/jobs/${jobId}`)
    return data
  },

  listJobs: async (limit = 20, offset = 0): Promise<{ jobs: StatementJob[]; total: number }> => {
    const { data } = await apiClient.get('/statements/jobs', { params: { limit, offset } })
    return data
  },

  findEligibleReferences: async (jobId: string) => {
    const { data } = await apiClient.get(
      `/statements/jobs/${jobId}/reference-transfer/eligible`
    )
    return data as {
      already_applied: boolean
      applied_reference?: Record<string, unknown>
      eligible_references: EligibleReference[]
      has_eligible: boolean
    }
  },

  getReferenceTransferPreview: async (
    jobId: string,
    referenceJobId: string
  ): Promise<ReferenceTransferPreviewResult> => {
    const { data } = await apiClient.get(
      `/statements/jobs/${jobId}/reference-transfer/preview/${referenceJobId}`
    )
    return data
  },

  applyReferenceTransfer: async (
    jobId: string,
    referenceJobId: string,
    selectedTransactionIds: string[],
  ) => {
    const { data } = await apiClient.post(
      `/statements/jobs/${jobId}/reference-transfer/apply`,
      {
        reference_job_id: referenceJobId,
        selected_transaction_ids: selectedTransactionIds,
        user_confirmed: true,
      }
    )
    return data as {
      success: boolean
      pre_classified_count: number
      coverage_pct: number
      reference_period: string
      was_stale: boolean
      message: string
    }
  },

  listCustomCategoryLabels: async (accountingCategory?: string): Promise<CustomCategoryLabel[]> => {
    const { data } = await apiClient.get<{ labels: CustomCategoryLabel[] }>(
      '/statements/custom-category-labels',
      { params: accountingCategory ? { accounting_category: accountingCategory } : undefined }
    )
    return data.labels
  },

  getDownloadUrl: async (jobId: string, format: 'pdf' | 'json') => {
    const { data } = await apiClient.get(`/statements/jobs/${jobId}/download/${format}`)
    return data as { download_url: string; expires_in_seconds: number; filename: string }
  },

  downloadCategoryReportPdf: async (
    jobId: string,
    side: 'income' | 'expense' | 'gambling_return' | 'gambling_stake',
    category: string
  ) => {
    const response = await apiClient.get<Blob>(`/statements/jobs/${jobId}/category-report/pdf`, {
      params: { side, category },
      responseType: 'blob',
    })

    return {
      blob: response.data,
      filename: filenameFromContentDisposition(response.headers['content-disposition']),
    }
  },

  submitCorrection: async (jobId: string, correction: Correction) => {
    const { data } = await apiClient.post(`/statements/jobs/${jobId}/correct`, correction)
    return data
  },

  classifyReportTransactions: async (
    jobId: string,
    classification: ReportClassificationRequest
  ): Promise<ReportClassificationResponse> => {
    const { data } = await apiClient.post<ReportClassificationResponse>(
      `/statements/jobs/${jobId}/classifications`,
      classification
    )
    return data
  },

}

export const clientAccountsApi = {
  list: async (search?: string, includeArchived = false) => {
    const { data } = await apiClient.get('/client-accounts', {
      params: { search, include_archived: includeArchived },
    })
    return data as {
      client_accounts: ClientAccount[]
      total: number
      colours: string[]
      business_types: string[]
    }
  },

  create: async (payload: CreateClientAccountPayload): Promise<ClientAccount> => {
    const { data } = await apiClient.post('/client-accounts', payload)
    return data
  },

  get: async (accountId: string): Promise<ClientAccount> => {
    const { data } = await apiClient.get(`/client-accounts/${accountId}`)
    return data
  },

  update: async (
    accountId: string,
    payload: Partial<CreateClientAccountPayload>
  ): Promise<ClientAccount> => {
    const { data } = await apiClient.patch(`/client-accounts/${accountId}`, payload)
    return data
  },

  archive: async (accountId: string) => {
    const { data } = await apiClient.post(`/client-accounts/${accountId}/archive`)
    return data
  },

  unarchive: async (accountId: string) => {
    const { data } = await apiClient.post(`/client-accounts/${accountId}/unarchive`)
    return data
  },

  delete: async (accountId: string) => {
    const { data } = await apiClient.delete(`/client-accounts/${accountId}`)
    return data
  },

  listJobs: async (
    accountId: string,
    limit = 20,
    offset = 0
  ): Promise<ClientAccountJobsResponse> => {
    const { data } = await apiClient.get(
      `/client-accounts/${accountId}/jobs`,
      { params: { limit, offset } }
    )
    return data
  },

  listUnassigned: async (limit = 20, offset = 0) => {
    const { data } = await apiClient.get(
      '/client-accounts/unassigned/jobs',
      { params: { limit, offset } }
    )
    return data
  },

  assignJob: async (jobId: string, clientAccountId: string | null) => {
    const { data } = await apiClient.patch(
      `/client-accounts/jobs/${jobId}/assign`,
      { client_account_id: clientAccountId }
    )
    return data
  },
}

export const reviewQueueApi = {
  getQueue: async (params?: {
    clientAccountId?: string
    sortBy?: 'amount_desc' | 'date_asc' | 'date_desc'
    limit?: number
    offset?: number
  }): Promise<ReviewQueueResponse> => {
    const { data } = await apiClient.get('/review-queue', {
      params: {
        client_account_id: params?.clientAccountId,
        sort_by: params?.sortBy ?? 'amount_desc',
        limit: params?.limit ?? 50,
        offset: params?.offset ?? 0,
      },
    })
    return data
  },

  getCount: async (): Promise<{ count: number }> => {
    const { data } = await apiClient.get('/review-queue/count')
    return data
  },

  exportCSV: async (clientAccountId?: string): Promise<void> => {
    const response = await apiClient.get<Blob>('/review-queue/export', {
      params: { client_account_id: clientAccountId },
      responseType: 'blob',
    })

    const url = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute(
      'download',
      `review_queue_${new Date().toISOString().slice(0, 10)}.csv`
    )
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
  },
}

export const exportsApi = {
  getCatalog: async (jobId: string): Promise<{
    job_id: string
    groups: ExportGroup[]
  }> => {
    const { data } = await apiClient.get(
      `/statements/jobs/${jobId}/exports/catalog`
    )
    return data
  },

  download: async (
    jobId: string,
    formatKey: string,
    filename?: string
  ): Promise<void> => {
    const response = await apiClient.get<Blob>(
      `/statements/jobs/${jobId}/exports/${formatKey}`,
      { responseType: 'blob' }
    )

    const contentDisposition = response.headers['content-disposition'] || ''
    const serverFilename = String(contentDisposition)
      .split('filename=')[1]
      ?.replace(/"/g, '')
      ?.trim()

    const finalFilename = filename || serverFilename || `export.${formatKey}`
    const url = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', finalFilename)
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
  },

  downloadPdf: async (jobId: string): Promise<void> => {
    const { download_url, filename } = await statementsApi.getDownloadUrl(jobId, 'pdf')
    const link = document.createElement('a')
    link.href = download_url
    link.setAttribute('download', filename || `report_${jobId}.pdf`)
    document.body.appendChild(link)
    link.click()
    link.remove()
  },
}
