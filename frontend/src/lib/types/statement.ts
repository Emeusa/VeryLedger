export type JobStatus = 'pending' | 'processing' | 'completed' | 'failed' | 'expired'

export type Platform =
  | 'opay' | 'palmpay' | 'moniepoint' | 'kuda'
  | 'nomba' | 'access' | 'gtbank' | 'zenith'
  | 'firstbank' | 'uba' | 'wema' | 'fcmb' | 'unknown'

export interface StatementJob {
  job_id: string
  status: JobStatus
  created_at: string
  report_name?: string | null
  filename: string
  platform: Platform | null
  client_account_id?: string | null
  client_account_name?: string | null
  client_account_colour?: string | null
  transaction_count?: number
  reconciliation_status?: string | null
  started_at?: string
  completed_at?: string
  summary?: {
    transaction_count: number
    classification_rate: number
    reconciliation_status: string
    requires_review: number
  }
  download_urls?: {
    pdf_available: boolean
    json_available: boolean
  }
  error?: string
  error_code?: string | null
  can_retry?: boolean
  poll_url?: string
  message?: string
}

export interface UploadResponse {
  job_id: string
  status: string
  report_name?: string | null
  message: string
  poll_url: string
}

export interface Transaction {
  transaction_id: string
  source_index?: number | null
  trans_date: string
  value_date: string
  description_raw: string
  debit: number
  credit: number
  balance_after: number | null
  direction: 'credit' | 'debit' | 'unknown'
  channel: string | null
  reference: string | null
  transaction_type: string | null
  counterparty_name: string | null
  counterparty_bank: string | null
  counterparty_account?: string | null
  accounting_category: string | null
  category_display: string | null
  category_group: string | null
  category_subgroup: string | null
  in_pnl: boolean
  pnl_side: 'income' | 'expense' | null
  requires_user_review: boolean
  classification_note: string | null
  classification_source?: string | null
  classification_confidence?: string | null
  review_status?: string | null
  user_classified?: boolean
  bulk_classified?: boolean
  pre_classified_from_reference?: boolean
  reference_job_id?: string | null
  reference_period?: string | null
  is_self_transfer: boolean
  is_reversal: boolean
  confidence: 'high' | 'medium' | 'low'
  flags: string[]
  amount_source: string
}

export interface Correction {
  counterparty_name: string
  accounting_category: string
  category_display: string
}

export interface ReportClassificationRequest {
  transaction_id: string
  accounting_category: string
  scope: 'single' | 'similar'
  custom_category_label?: string
}

export interface ReportClassificationResponse {
  message: string
  status: 'completed'
  operation_type?: 'classify' | 'edit'
  affected_transaction_ids: string[]
  affected_count: number
  unresolved_count: number | null
  category_display: string | null
  pdf_updated: boolean
  warning?: string | null
}

export interface CustomCategoryLabel {
  id: string
  accounting_category: string
  label: string
  use_count: number
  created_at?: string | null
  updated_at?: string | null
}
