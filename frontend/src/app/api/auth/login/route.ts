import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { checkRateLimit, rateLimitResponse } from '@/lib/security/rateLimit'
import { verifyTurnstile } from '@/lib/security/turnstile'
import { createRouteClient } from '@/lib/supabase/route'

const loginSchema = z.object({
  email: z.string().trim().email().max(254),
  password: z.string().min(6).max(512),
  turnstileToken: z.string().optional(),
}).strict()

export async function POST(request: NextRequest) {
  let payload: z.infer<typeof loginSchema>

  try {
    payload = loginSchema.parse(await request.json())
  } catch {
    return NextResponse.json(
      { error: 'Invalid request.' },
      { status: 400 }
    )
  }

  const limit = await checkRateLimit(request, {
    action: 'login',
    subject: payload.email,
    limit: 5,
    windowSeconds: 60,
  })

  if (!limit.allowed) {
    return rateLimitResponse(limit)
  }

  if (!(await verifyTurnstile(request, payload.turnstileToken))) {
    return NextResponse.json(
      { error: 'Security check failed.' },
      { status: 400 }
    )
  }

  const { supabase, applyCookies } = createRouteClient(request)
  const { error } = await supabase.auth.signInWithPassword({
    email: payload.email,
    password: payload.password,
  })

  if (error) {
    return NextResponse.json(
      { error: 'Invalid email or password.' },
      { status: 401 }
    )
  }

  return applyCookies(NextResponse.json({ ok: true }))
}

