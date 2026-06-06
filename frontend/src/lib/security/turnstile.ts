import { NextRequest } from 'next/server'

function getClientIp(request: NextRequest) {
  const forwarded = request.headers.get('x-forwarded-for')
  if (forwarded) {
    return forwarded.split(',')[0]?.trim()
  }
  return request.headers.get('cf-connecting-ip') || request.headers.get('x-real-ip')
}

export async function verifyTurnstile(
  request: NextRequest,
  token: string | undefined
) {
  const secret = process.env.TURNSTILE_SECRET_KEY

  if (!secret) {
    return process.env.NODE_ENV !== 'production'
  }

  if (!token) {
    return false
  }

  const form = new FormData()
  form.append('secret', secret)
  form.append('response', token)

  const remoteIp = getClientIp(request)
  if (remoteIp) {
    form.append('remoteip', remoteIp)
  }

  const response = await fetch(
    'https://challenges.cloudflare.com/turnstile/v0/siteverify',
    {
      method: 'POST',
      body: form,
    }
  )

  if (!response.ok) {
    return false
  }

  const data = await response.json() as { success?: boolean }
  return data.success === true
}

