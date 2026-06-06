import { NextRequest, NextResponse } from 'next/server'

type LimitResult = {
  allowed: boolean
  limit: number
  remaining: number
  retryAfter: number
}

type MemoryEntry = {
  count: number
  resetAt: number
}

const memoryStore = new Map<string, MemoryEntry>()

function nowSeconds() {
  return Math.floor(Date.now() / 1000)
}

function getClientIp(request: NextRequest) {
  const forwarded = request.headers.get('x-forwarded-for')
  if (forwarded) {
    return forwarded.split(',')[0]?.trim() || 'unknown'
  }

  return (
    request.headers.get('x-real-ip') ||
    request.headers.get('cf-connecting-ip') ||
    'unknown'
  )
}

async function upstashFixedWindow(
  key: string,
  limit: number,
  windowSeconds: number
): Promise<LimitResult | null> {
  const url = process.env.UPSTASH_REDIS_REST_URL
  const token = process.env.UPSTASH_REDIS_REST_TOKEN

  if (!url || !token) {
    return null
  }

  const response = await fetch(`${url.replace(/\/$/, '')}/pipeline`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify([
      ['INCR', key],
      ['EXPIRE', key, windowSeconds, 'NX'],
      ['TTL', key],
    ]),
  })

  if (!response.ok) {
    throw new Error('Rate limit backend unavailable')
  }

  const data = await response.json() as Array<{ result?: number }>
  const count = Number(data[0]?.result || 0)
  const ttl = Math.max(1, Number(data[2]?.result || windowSeconds))
  const remaining = Math.max(0, limit - count)

  return {
    allowed: count <= limit,
    limit,
    remaining,
    retryAfter: count > limit ? ttl : 0,
  }
}

function memoryFixedWindow(
  key: string,
  limit: number,
  windowSeconds: number
): LimitResult {
  const now = nowSeconds()
  const existing = memoryStore.get(key)

  if (!existing || existing.resetAt <= now) {
    const resetAt = now + windowSeconds
    memoryStore.set(key, { count: 1, resetAt })
    return {
      allowed: true,
      limit,
      remaining: Math.max(0, limit - 1),
      retryAfter: 0,
    }
  }

  existing.count += 1
  const retryAfter = Math.max(1, existing.resetAt - now)

  return {
    allowed: existing.count <= limit,
    limit,
    remaining: Math.max(0, limit - existing.count),
    retryAfter: existing.count > limit ? retryAfter : 0,
  }
}

export async function checkRateLimit(
  request: NextRequest,
  options: {
    action: string
    subject?: string
    limit: number
    windowSeconds: number
  }
) {
  const ip = getClientIp(request)
  const subject = options.subject?.toLowerCase().trim() || 'anonymous'
  const key = `rl:${options.action}:${subject}:${ip}`

  try {
    return (
      await upstashFixedWindow(key, options.limit, options.windowSeconds)
    ) || memoryFixedWindow(key, options.limit, options.windowSeconds)
  } catch {
    if (process.env.NODE_ENV === 'production') {
      return {
        allowed: false,
        limit: options.limit,
        remaining: 0,
        retryAfter: options.windowSeconds,
      }
    }

    return memoryFixedWindow(key, options.limit, options.windowSeconds)
  }
}

export function rateLimitResponse(result: LimitResult) {
  return NextResponse.json(
    { error: 'Too many requests', retryAfter: result.retryAfter },
    {
      status: 429,
      headers: {
        'Retry-After': String(result.retryAfter),
        'X-RateLimit-Limit': String(result.limit),
        'X-RateLimit-Remaining': String(result.remaining),
      },
    }
  )
}

