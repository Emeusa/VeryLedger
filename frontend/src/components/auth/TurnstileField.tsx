'use client'

import { useEffect } from 'react'
import Script from 'next/script'

interface Props {
  token: string
  onToken: (token: string) => void
}

declare global {
  interface Window {
    turnstile?: {
      render: (
        target: string | HTMLElement,
        options: {
          sitekey: string
          callback: (token: string) => void
          'expired-callback'?: () => void
          'error-callback'?: () => void
        }
      ) => string
      reset: (widgetId?: string) => void
    }
    __veryledgerTurnstileToken?: (token: string) => void
    __veryledgerTurnstileExpired?: () => void
  }
}

export function TurnstileField({ token, onToken }: Props) {
  const siteKey = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY

  useEffect(() => {
    window.__veryledgerTurnstileToken = (nextToken: string) => {
      window.dispatchEvent(new CustomEvent('veryledger-turnstile', { detail: nextToken }))
    }
    window.__veryledgerTurnstileExpired = () => {
      window.dispatchEvent(new CustomEvent('veryledger-turnstile', { detail: '' }))
    }

    return () => {
      delete window.__veryledgerTurnstileToken
      delete window.__veryledgerTurnstileExpired
    }
  }, [])

  if (!siteKey) {
    return <input type="hidden" value={token} readOnly />
  }

  return (
    <>
      <Script
        src="https://challenges.cloudflare.com/turnstile/v0/api.js"
        async
        defer
      />
      <div
        className="cf-turnstile"
        data-sitekey={siteKey}
        data-callback="__veryledgerTurnstileToken"
        data-expired-callback="__veryledgerTurnstileExpired"
      />
      <TurnstileListener onToken={onToken} />
    </>
  )
}

function TurnstileListener({ onToken }: { onToken: (token: string) => void }) {
  useEffect(() => {
    function handleTurnstile(event: Event) {
      const custom = event as CustomEvent<string>
      onToken(custom.detail || '')
    }

    window.addEventListener('veryledger-turnstile', handleTurnstile)
    return () => window.removeEventListener('veryledger-turnstile', handleTurnstile)
  }, [onToken])

  return null
}
