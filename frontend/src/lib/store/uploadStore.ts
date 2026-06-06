import { create } from 'zustand'
import type { JobStatus } from '@/lib/types/statement'

interface UploadState {
  // Current upload
  jobId: string | null
  jobStatus: JobStatus | null
  filename: string | null
  uploadProgress: number
  isUploading: boolean
  error: string | null

  // Actions
  startUpload: (filename: string) => void
  setProgress: (progress: number) => void
  setJobId: (jobId: string) => void
  setJobStatus: (status: JobStatus) => void
  setError: (error: string) => void
  reset: () => void
}

const initialState = {
  jobId: null,
  jobStatus: null,
  filename: null,
  uploadProgress: 0,
  isUploading: false,
  error: null,
}

export const useUploadStore = create<UploadState>((set) => ({
  ...initialState,

  startUpload: (filename) => set({
    filename,
    isUploading: true,
    uploadProgress: 0,
    error: null,
    jobId: null,
    jobStatus: null
  }),

  setProgress: (uploadProgress) => set({ uploadProgress }),

  setJobId: (jobId) => set({ jobId, isUploading: false, uploadProgress: 100 }),

  setJobStatus: (jobStatus) => set({ jobStatus }),

  setError: (error) => set({ error, isUploading: false }),

  reset: () => set(initialState),
}))
