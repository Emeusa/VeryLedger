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
    __bstatTurnstileToken?: (token: string) => void
    __bstatTurnstileExpired?: () => void
  }
}

export function TurnstileField({ token, onToken }: Props) {
  const siteKey = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY

  useEffect(() => {
    window.__bstatTurnstileToken = (nextToken: string) => {
      window.dispatchEvent(new CustomEvent('bstat-turnstile', { detail: nextToken }))
    }
    window.__bstatTurnstileExpired = () => {
      window.dispatchEvent(new CustomEvent('bstat-turnstile', { detail: '' }))
    }

    return () => {
      delete window.__bstatTurnstileToken
      delete window.__bstatTurnstileExpired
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
        data-callback="__bstatTurnstileToken"
        data-expired-callback="__bstatTurnstileExpired"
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

    window.addEventListener('bstat-turnstile', handleTurnstile)
    return () => window.removeEventListener('bstat-turnstile', handleTurnstile)
  }, [onToken])

  return null
}
