import { NextRequest, NextResponse } from 'next/server'
import { z } from 'zod'
import { checkRateLimit, rateLimitResponse } from '@/lib/security/rateLimit'
import { verifyTurnstile } from '@/lib/security/turnstile'
import { createRouteClient } from '@/lib/supabase/route'

const registerSchema = z.object({
  fullName: z.string().trim().min(2).max(120),
  email: z.string().trim().email().max(254),
  password: z.string().min(8).max(512),
  turnstileToken: z.string().optional(),
}).strict()

export async function POST(request: NextRequest) {
  let payload: z.infer<typeof registerSchema>

  try {
    payload = registerSchema.parse(await request.json())
  } catch {
    return NextResponse.json(
      { error: 'Invalid request.' },
      { status: 400 }
    )
  }

  const limit = await checkRateLimit(request, {
    action: 'register',
    subject: payload.email,
    limit: 3,
    windowSeconds: 3600,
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
  const { error } = await supabase.auth.signUp({
    email: payload.email,
    password: payload.password,
    options: {
      data: {
        full_name: payload.fullName,
      },
    },
  })

  if (error) {
    return NextResponse.json(
      { error: 'Could not create account. Please try again.' },
      { status: 400 }
    )
  }

  return applyCookies(NextResponse.json({ ok: true }))
}

