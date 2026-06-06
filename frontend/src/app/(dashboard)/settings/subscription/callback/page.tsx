'use client'

import Link from 'next/link'
import { Suspense, useEffect, useRef, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { CheckCircle2, Loader2, XCircle } from 'lucide-react'

import { Button, buttonVariants } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { subscriptionsApi } from '@/lib/api/subscriptions'
import { cn } from '@/lib/utils'

type CallbackState =
  | { status: 'loading'; message: string }
  | { status: 'success'; message: string }
  | { status: 'error'; message: string }

function getErrorMessage(error: unknown) {
  if (
    typeof error === 'object' &&
    error !== null &&
    'response' in error &&
    typeof error.response === 'object' &&
    error.response !== null &&
    'data' in error.response
  ) {
    const data = error.response.data as {
      detail?: string | { message?: string; code?: string }
      message?: string
    }
    if (typeof data.detail === 'string') return data.detail
    if (data.detail?.message) return data.detail.message
    if (data.detail?.code) return data.detail.code
    if (data.message) return data.message
  }

  return error instanceof Error
    ? error.message
    : 'Payment verification failed. Please try again.'
}

function CallbackLoadingCard() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Card className="w-full max-w-md rounded-lg border-slate-200 bg-white text-center">
        <CardHeader>
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-slate-50">
            <Loader2 className="h-6 w-6 animate-spin text-brand-600" />
          </div>
          <CardTitle className="text-slate-900">Completing subscription</CardTitle>
          <CardDescription>Preparing payment verification...</CardDescription>
        </CardHeader>
      </Card>
    </div>
  )
}

function SubscriptionCallbackContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const reference = searchParams.get('reference')
  const hasStarted = useRef(false)
  const redirectTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [state, setState] = useState<CallbackState>(() =>
    reference
      ? {
          status: 'loading',
          message: 'Verifying your payment...',
        }
      : {
          status: 'error',
          message: 'Payment reference is missing. Return to pricing and try again.',
        }
  )

  useEffect(() => {
    if (hasStarted.current) return
    if (!reference) {
      return
    }

    hasStarted.current = true
    const verifiedReference = reference
    let isActive = true

    async function completeSubscription() {
      try {
        const result = await subscriptionsApi.completeCallback(verifiedReference)
        if (!isActive) return

        setState({
          status: 'success',
          message: result.message || 'Your subscription is now active.',
        })
        redirectTimer.current = setTimeout(() => {
          router.push('/dashboard')
        }, 3000)
      } catch (error) {
        if (!isActive) return

        setState({
          status: 'error',
          message: getErrorMessage(error),
        })
      }
    }

    completeSubscription()

    return () => {
      isActive = false
      if (redirectTimer.current) clearTimeout(redirectTimer.current)
    }
  }, [reference, router])

  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Card className="w-full max-w-md rounded-lg border-slate-200 bg-white text-center">
        <CardHeader>
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-slate-50">
            {state.status === 'loading' && (
              <Loader2 className="h-6 w-6 animate-spin text-brand-600" />
            )}
            {state.status === 'success' && (
              <CheckCircle2 className="h-6 w-6 text-emerald-600" />
            )}
            {state.status === 'error' && (
              <XCircle className="h-6 w-6 text-red-500" />
            )}
          </div>
          <CardTitle className="text-slate-900">
            {state.status === 'loading' && 'Completing subscription'}
            {state.status === 'success' && 'Subscription activated'}
            {state.status === 'error' && 'Payment verification failed'}
          </CardTitle>
          <CardDescription>{state.message}</CardDescription>
        </CardHeader>
        <CardContent>
          {state.status === 'success' && (
            <p className="text-xs text-slate-500">
              Redirecting to dashboard in 3 seconds...
            </p>
          )}

          {state.status === 'error' && (
            <div className="flex flex-col gap-2 sm:flex-row sm:justify-center">
              <Link
                href="/pricing"
                className={cn(buttonVariants({ variant: 'default' }), 'w-full sm:w-auto')}
              >
                Back to pricing
              </Link>
              <Button
                variant="outline"
                onClick={() => router.push('/settings/subscription')}
              >
                Subscription settings
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

export default function SubscriptionCallbackPage() {
  return (
    <Suspense fallback={<CallbackLoadingCard />}>
      <SubscriptionCallbackContent />
    </Suspense>
  )
}
