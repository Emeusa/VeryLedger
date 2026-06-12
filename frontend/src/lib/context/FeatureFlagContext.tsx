'use client'

import { useQuery } from '@tanstack/react-query'
import { createContext, ReactNode, useContext } from 'react'
import apiClient from '@/lib/api/client'

export const Features = {
  CLIENT_ACCOUNTS: 'client_accounts',
} as const

export type FeatureName = typeof Features[keyof typeof Features]

interface FeatureFlagContextType {
  flags: Record<string, boolean>
  isLoading: boolean
  isEnabled: (feature: FeatureName) => boolean
  refresh: () => Promise<void>
}

const FeatureFlagContext = createContext<FeatureFlagContextType>({
  flags: {},
  isLoading: true,
  isEnabled: () => false,
  refresh: async () => {},
})

export function FeatureFlagProvider({ children }: { children: ReactNode }) {
  const {
    data: flags = {},
    isLoading,
    refetch,
  } = useQuery<Record<string, boolean>>({
    queryKey: ['feature-flags'],
    queryFn: async () => {
      const { data } = await apiClient.get('/client-accounts/meta/options')
      return {
        [Features.CLIENT_ACCOUNTS]: data.feature_enabled ?? false,
      }
    },
    retry: false,
    staleTime: 5 * 60 * 1000,
  })

  const isEnabled = (feature: FeatureName): boolean => {
    return flags[feature] ?? false
  }

  const refresh = async () => {
    await refetch()
  }

  return (
    <FeatureFlagContext.Provider value={{ flags, isLoading, isEnabled, refresh }}>
      {children}
    </FeatureFlagContext.Provider>
  )
}

export function useFeatureFlags() {
  return useContext(FeatureFlagContext)
}

export function useFeature(feature: FeatureName): boolean {
  const { isEnabled } = useFeatureFlags()
  return isEnabled(feature)
}
