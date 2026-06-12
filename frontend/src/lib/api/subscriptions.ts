import apiClient from './client'

export type PlanName = 'free' | 'business' | 'practice'

export interface PlanDisplay {
  plan: PlanName
  display_name: string
  tagline: string
  price_display: string
  price_kobo: number
  trial_days: number
  uploads_per_month: number
  pages_per_month: number
  max_active_clients: number
  features: {
    bulk_classification: boolean
    category_reports: boolean
    reference_transfer: boolean
    client_accounts: boolean
    branded_reports: boolean
    review_queue: boolean
    classification_edit: boolean
    csv_export: boolean
    excel_export: boolean
  }
  support_tier: 'none' | 'basic' | 'priority' | string
  extra_client_price_display: string | null
}

export interface CurrentSubscription {
  plan: PlanName
  plan_display: string
  status: string
  is_on_trial: boolean
  trial_ends_at: string | null
  current_period_end: string | null
  cancelled_at: string | null
  usage: {
    uploads_used: number
    uploads_limit: number
    pages_used: number
    pages_limit: number
    period_resets_at: string | null
    upload_pct: number
    page_pct: number
  }
  features: {
    bulk_classification: boolean
    category_reports: boolean
    reference_transfer: boolean
    client_accounts: boolean
    branded_reports: boolean
    review_queue: boolean
    classification_edit: boolean
  }
  review_queue_count: number
  extra_clients_purchased: number
}

export interface SubscriptionCallbackResult {
  success: boolean
  plan: PlanName
  message: string
}

export interface CancelSubscriptionResult {
  success: boolean
  access_until: string | null
  message: string
}

export const subscriptionsApi = {
  getPlans: async (): Promise<PlanDisplay[]> => {
    const { data } = await apiClient.get<{ plans: PlanDisplay[] }>('/subscriptions/plans')
    return data.plans
  },

  getMe: async (): Promise<CurrentSubscription> => {
    const { data } = await apiClient.get<CurrentSubscription>('/subscriptions/me')
    return data
  },

  initiate: async (plan: Exclude<PlanName, 'free'>) => {
    const { data } = await apiClient.post('/subscriptions/initiate', { plan })
    return data as {
      authorization_url: string
      reference: string
      is_trial: boolean
      trial_days: number
    }
  },

  cancel: async (reason?: string): Promise<CancelSubscriptionResult> => {
    const { data } = await apiClient.post<CancelSubscriptionResult>(
      '/subscriptions/cancel',
      { reason }
    )
    return data
  },

  completeCallback: async (
    reference: string
  ): Promise<SubscriptionCallbackResult> => {
    const { data } = await apiClient.get<SubscriptionCallbackResult>(
      '/subscriptions/callback',
      { params: { reference } }
    )
    return data
  },
}
