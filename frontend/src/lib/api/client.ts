import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios'
import { createClient } from '@/lib/supabase/client'

type ApiErrorBody = {
  code?: string
  message?: string
  detail?: string | {
    code?: string
    message?: string
  }
}

const apiClient = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

// Attach Supabase JWT to every request.
apiClient.interceptors.request.use(async (config: InternalAxiosRequestConfig) => {
  const supabase = createClient()
  const {
    data: { session },
  } = await supabase.auth.getSession()

  if (session?.access_token) {
    config.headers.Authorization = `Bearer ${session.access_token}`
  }

  return config
})

// Global error handling.
apiClient.interceptors.response.use(
  response => response,
  (error: AxiosError<ApiErrorBody>) => {
    const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1'
    const data = error.response?.data
    const detail = data?.detail
    const message =
      data?.message ||
      (typeof detail === 'string' ? detail : detail?.message) ||
      data?.code ||
      (typeof detail === 'object' ? detail?.code : undefined)

    if (!error.response) {
      if (error.code === 'ECONNABORTED' || error.message.toLowerCase().includes('timeout')) {
        return Promise.reject(
          new Error('The request took too long, but it may still have completed. Refresh the report.')
        )
      }

      return Promise.reject(
        new Error(`Backend API is not reachable. Make sure the backend is running on ${apiBaseUrl.replace(/\/api\/v1$/, '')}.`)
      )
    }

    return Promise.reject(new Error(message || error.message || 'Request failed. Please try again.'))
  }
)

export default apiClient
