import apiClient from './client'

export interface DashboardSummary {
  latestNetPosition: number
  completedStatements: number
  pendingReview: number
  uploadedThisMonth: number
}

export const dashboardApi = {
  getSummary: async (): Promise<DashboardSummary> => {
    const { data } = await apiClient.get<DashboardSummary>('/dashboard/summary')
    return data
  },
}
